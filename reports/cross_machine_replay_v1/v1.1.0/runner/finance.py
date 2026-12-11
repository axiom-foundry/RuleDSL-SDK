"""Replay the v1.1.0 finance fixtures through the published binding and compiler."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

INPUTS = Path(__file__).resolve().parent / "inputs"


def read(name):
    return json.loads((INPUTS / name).read_bytes())


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check(condition, message):
    if not condition:
        raise ValueError(str(message))


def record(decision):
    return {"action": decision.action, "matched": decision.matched, "rule": decision.rule_name,
            "outputs": decision.outputs, "amount": decision.amount, "currency": decision.currency,
            "window_count": decision.window_count, "window_unit": decision.window_unit}


def run(engine, bundle, out, serialize_decision):
    import ruledsl

    business = read("business.json")
    expected = read("expected.json")
    programs = {name: engine.compile(text) for name, text in business["policies"].items()}
    digests = {name: sha(code.data) for name, code in programs.items()}
    check(digests == expected["bytecode_sha256"], "Compiled finance policies differ from the reference")
    observed = []
    for case in business["cases"]:
        d = engine.evaluate(programs[case["policy"]], case["fields"], now_utc_ms=business["now_utc_ms"])
        check(d.matched and d.action == case["expected_action"], (case, record(d)))
        observed.append(record(d))

    rule = INPUTS / "usd_spending_limit.rule"
    code = engine.compile(rule.read_text(encoding="utf-8"))
    info = engine.check_compatibility(code)
    check(info["compatible"] and (info["axbc_version"], info["lang_minor"]) == (4, 10), info)
    compiler = bundle / "bin" / ("ruledslc.exe" if os.name == "nt" else "ruledslc")
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "usd.axbc"
        cli_env = os.environ.copy()
        if "RULEDSL_CLI_RUNTIME" in cli_env:
            cli_env["LD_LIBRARY_PATH"] = cli_env["RULEDSL_CLI_RUNTIME"]
        subprocess.run([str(compiler), "compile", str(rule), "-o", str(target)], check=True, env=cli_env)
        check(target.read_bytes() == code.data, "USD bytecode differs between CLI and binding")

    dollars = []
    raw_cases = {1000000000: "USD-AT", 1000000001: "USD-OVER"}
    for case in expected["usd"]:
        fields = case["fields"]
        d = engine.evaluate(code, fields)
        check(d.matched, fields)
        dollars.append({"usd": case["usd"], "fields": fields, "action": d.action, "matched_rule": d.rule_name})
        name = raw_cases.get(fields["amount_cents"])
        if name:
            raw = serialize_decision(0, d)
            (out / (name + ".bin")).write_bytes(raw)
            check(raw == (INPUTS / (name + ".bin")).read_bytes(), name)

    for fields in ({"currency": "EUR", "amount_cents": 1000000000}, {"currency": "USD", "amount_cents": -1}):
        fallback = engine.evaluate(code, fields)
        check(fallback.action == "REVIEW" and fallback.rule_name == "other_input", fields)
    try:
        engine.evaluate(code, {"currency": "USD"})
    except ruledsl.EvalError as exc:
        check(exc.code == 11 and "UNKNOWN_PATH" in str(exc), str(exc))
        missing = exc.code
    else:
        raise ValueError("Missing USD amount was accepted")

    receipt = {"business": observed, "bytecode_sha256": digests, "usd": dollars,
               "usd_bytecode_sha256": sha(code.data), "usd_source_sha256": sha(rule.read_bytes()),
               "other_currency_and_negative_amount": fallback.action, "missing_amount_error": missing}
    data = canonical(receipt)
    (out / "finance.json").write_bytes(data)
    check(data == canonical(expected), "Finance record differs from the frozen expectations")

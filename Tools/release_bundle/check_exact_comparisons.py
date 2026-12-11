"""Exercise both numeric comparison profiles through an unpacked SDK's binding and CLI."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


# The published 1.0.3 compiler produced these bytes for the unmarked example.
LEGACY_CAP_SHA256 = "d3f1e6708763e377f198d449cb471ef300713a26d24481682b156996ed003d43"


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def check_cli(cli, rule, legacy_source, exact, temp):
    output = temp / "cap.axbc"
    manifest = temp / "compile.json"
    subprocess.run([cli, "compile", rule, "-o", output, "--emit-manifest", manifest], check=True)
    check(output.read_bytes() == exact.data, "CLI and binding produced different bytes")
    metadata = json.loads(manifest.read_bytes())
    check((metadata["language_version"], metadata["target"]) == ("0.10", "axbc4"), metadata)
    result = subprocess.run([cli, "verify", output], check=True, stdout=subprocess.PIPE)
    check({"STATUS=OK", "AXBC=4", "LANG=0.10"}.issubset(result.stdout.decode().splitlines()),
          "CLI did not report the compiled profile")

    unmarked = temp / "unmarked.rule"
    unmarked.write_text(legacy_source, encoding="utf-8")
    for selector in (["--lang", "0.10"], ["--target", "axbc4"], ["--target", "axbc4", "--target", "axbc4"]):
        subprocess.run([cli, "compile", unmarked, "-o", output] + selector, check=True)
        check(output.read_bytes() == exact.data, selector)
    for source, selectors in ((rule, ["--target", "axbc3"]),
                              (rule, ["--lang", "0.9"]),
                              (unmarked, ["--lang", "0.10", "--target", "axbc3"]),
                              (unmarked, ["--lang", "0.10", "--lang", "0.9"]),
                              (unmarked, ["--target", "axbc4", "--target", "axbc3"]),
                              (unmarked, ["--target", "axbc3", "--target", "axbc4"])):
        rejected = temp / "rejected.axbc"
        status = subprocess.run([cli, "compile", source, "-o", rejected] + selectors,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        check(status.returncode == 4 and not rejected.exists(), selectors)


def run(bundle):
    sys.path.insert(0, str(bundle / "bindings/python"))
    import ruledsl

    native = bundle / "bin"
    library = native / ("ruledsl_capi.dll" if os.name == "nt" else "libruledsl_capi.so")
    cli = native / ("ruledslc.exe" if os.name == "nt" else "ruledslc")
    rule = bundle / "examples/02_threshold_gate/exact_minor_units.rule"
    source = rule.read_text(encoding="utf-8")
    legacy_source = source.replace("exact_comparisons;", "")
    check(source != legacy_source, "Sample must opt into exact comparisons")
    with ruledsl.RuleDSL(str(library)) as engine, tempfile.TemporaryDirectory() as tmp:
        receipt = {"engine": engine.version()}
        for profile, text, schema, minor, above in (
                ("legacy", legacy_source, 3, 9, "ALLOW"), ("exact", source, 4, 10, "REVIEW")):
            bytecode = engine.compile(text)
            info = engine.check_compatibility(bytecode)
            check(info["compatible"] and (info["axbc_version"], info["lang_minor"]) == (schema, minor), info)
            digest = hashlib.sha256(bytecode.data).hexdigest()
            if profile == "legacy":
                check(digest == LEGACY_CAP_SHA256, "Legacy policy changed from its v1.0.3 bytes")
            results = {}
            for amount, action in ((999999999, "ALLOW"), (1000000000, "ALLOW"),
                                   (1000000001, above), (1000000002, "REVIEW")):
                decision = engine.evaluate(bytecode, {"amount_minor": amount})
                check(decision.matched and decision.action == action, (profile, amount, decision))
                results[str(amount)] = decision.action
            receipt[profile] = {"axbc": schema, "sha256": digest, "cap_decisions": results}

        check_cli(cli, rule, legacy_source, engine.compile(source), Path(tmp))
        for expression, fields, expected in (
                ("merchant_id == 1234567890", {"merchant_id": 1234567891}, False),
                ("merchant_id in [1234567890, 4444444444]", {"merchant_id": 1234567891}, False),
                ("merchant_id in [1234567890, 4444444444]", {"merchant_id": 1234567890}, True),
                ("now_utc_ms < 1700000000000", {"now_utc_ms": 1699999999999}, True),
                ("amount > 10000000", {"amount": 10000000.01}, True),
                ("amount_minor < 9007199254740991", {"amount_minor": 9007199254740990}, True)):
            policy = "exact_comparisons; rule selected { when " + expression + "; then decline; }"
            decision = engine.evaluate(engine.compile(policy), fields)
            check(decision.matched == expected, (expression, fields, decision))

        body = "rule exact_comparisons { when exact_comparisons > 1000000000; then review; }"
        for prefix, expected in (("", False), ("\ufeff/* opt in */\nExAcT_CoMpArIsOnS; ", True)):
            decision = engine.evaluate(engine.compile(prefix + body), {"exact_comparisons": 1000000001})
            check(decision.matched == expected, "The directive must remain a contextual keyword")
        for malformed in (body + " exact_comparisons;", "exact_comparisons; exact_comparisons; " + body):
            try:
                engine.compile(malformed)
            except ruledsl.CompileError:
                continue
            raise ValueError("Accepted misplaced or duplicate comparison directive")
        return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    print(json.dumps(run(parser.parse_args().bundle.resolve()), sort_keys=True))

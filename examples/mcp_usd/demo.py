"""Replay the five USD preview records through the released RuleDSL MCP server."""

import hashlib
import io
import json
import os
from pathlib import Path
import platform
import sys
import tarfile
import tempfile
import urllib.request
import zipfile

from ruledsl_mcp.errors import canonical_json
from ruledsl_mcp.smoke import JsonRpcStdioClient, SmokeFailure, tool_result_payload


HERE = Path(__file__).resolve().parent
PREVIEW = HERE.parents[1] / "site" / "mcp" / "records.json"
RELEASE = "v1.1.1"
ASSETS = {
    "Linux": ("linux", ".tar.gz", "libruledsl_capi.so",
              "826e592ac09a1ca874ac22748c93d5e5cf98d9b80dbaa5cfd08019e8d828cfb7"),
    "Windows": ("windows", ".zip", "ruledsl_capi.dll",
                "f16117944a7be8b211b994255ad8e37d501e8eb3f7f94d09340d4a3a45007751"),
}
CASES = {
    "limit":   ("$5,000.00",       {},                             "ALLOW"),
    "cent":    ("$5,000.01",       {"amount_minor": 500001},       "REVIEW"),
    "blocked": ("Blocked supplier", {"supplier_status": "blocked"}, "DECLINE"),
    "budget":  ("No budget",        {"budget_available": False},    "REVIEW"),
    "new":     ("New supplier",     {"supplier_status": "new"},     "REVIEW"),
}


def save_once(path, data):
    if path.exists():
        if path.read_bytes() != data:
            raise SmokeFailure(f"{path} differs from the demo. Use a fresh virtual environment.")
    else:
        with path.open("xb") as output:
            output.write(data)


def engine(directory):
    system = platform.system()
    if (system not in ASSETS or platform.machine().lower() not in ("x86_64", "amd64")
            or sys.maxsize <= 2**32):
        raise SmokeFailure("Use 64-bit Python on x86-64 Windows or Linux.")
    target, suffix, library, expected = ASSETS[system]
    stem = f"RuleDSL-SDK-{RELEASE}-{target}-x86_64"
    archive = directory / (stem + suffix)
    if archive.exists():
        data = archive.read_bytes()
    else:
        url = f"https://github.com/axiom-foundry/RuleDSL-SDK/releases/download/{RELEASE}/{archive.name}"
        print(f"Downloading {archive.name} from GitHub Releases...")
        with urllib.request.urlopen(url, timeout=60) as response:
            data = response.read()
    if hashlib.sha256(data).hexdigest() != expected:
        raise SmokeFailure(f"SHA-256 mismatch for {archive.name}. Stopping before extraction.")
    save_once(archive, data)

    # Only copy the known library and notices from the verified release.
    members = ("LICENSE", "NOTICE", "bin/" + library)
    if system == "Windows":
        with zipfile.ZipFile(io.BytesIO(data)) as bundle:
            for member in members:
                save_once(directory / Path(member).name, bundle.read(f"{stem}/{member}"))
    else:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as bundle:
            for member in members:
                with bundle.extractfile(f"{stem}/{member}") as source:
                    save_once(directory / Path(member).name, source.read())
    return directory / library


def replay(command, log):
    references = json.loads(PREVIEW.read_text(encoding="utf-8"))
    if set(references) != set(CASES):
        raise SmokeFailure("The list of preview cases has changed.")
    base = dict(amount_minor=500000, currency="USD", supplier_status="approved",
                budget_available=True, manual_review_required=False)
    client = JsonRpcStdioClient(command, dict(os.environ))
    try:
        client.request("initialize", {
            "protocolVersion": "2025-11-25", "capabilities": {},
            "clientInfo": {"name": "ruledsl-one-cent", "version": "1.0"},
        })
        client.notify("notifications/initialized")
        for key, (label, change, expected) in CASES.items():
            args = {"rule_id": "purchase_approval", "fields": {**base, **change},
                    "now_utc_ms": 1700000000000}
            result = client.request("tools/call", {"name": "evaluate_case", "arguments": args})
            if result.get("isError"):
                raise SmokeFailure(f"MCP rejected the {label} example.")
            record = tool_result_payload(result)
            if canonical_json(record) != canonical_json(references[key]):
                raise SmokeFailure(f"The live result differs from the preview for {label}.")
            action = {0: "ALLOW", 1: "DECLINE", 2: "REVIEW"}.get(record["decision"]["action_type"])
            if action != expected:
                raise SmokeFailure(f"Expected {expected} for {label}, got {action}.")
            print(f"{label:<17}  {action:<7}  {record['decision']['rule_name']}")
    finally:
        client.close()
        # The 1.2.1 client stops the process but leaves both read pipes open.
        client._reader.join()
        client._stderr_reader.join()
        client.proc.stdout.close()
        client.proc.stderr.close()
    if log.read_text(encoding="utf-8").splitlines() != [canonical_json(references[k]) for k in CASES]:
        raise SmokeFailure("The local decision log differs from the five preview records.")


def main():
    if sys.prefix == sys.base_prefix:
        raise SmokeFailure("Run the demo with the virtual environment's Python as in the quickstart.")
    directory = Path(sys.prefix) / "ruledsl-usd"
    directory.mkdir(exist_ok=True)
    library = engine(directory)
    command = [sys.executable, "-I", "-m", "ruledsl_mcp.server",
               "--rules", str(HERE / "rules"), "--engine-lib", str(library)]
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "sample.jsonl"
        replay(command + ["--decision-log", str(log)], log)
    print("5/5 decisions matched the preview.")
    # Provide a snippet for the user. Never open or change an AI client's settings.
    config = directory / "client.json"
    server = {"command": command[0],
              "args": command[1:] + ["--decision-log", str(directory / "decisions.jsonl")]}
    save_once(config, json.dumps({"mcpServers": {"ruledsl_usd": server}}, indent=2).encode())
    print(f"Optional MCP client settings saved in {config}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, SmokeFailure) as error:
        sys.exit(f"Demo stopped. {error}")

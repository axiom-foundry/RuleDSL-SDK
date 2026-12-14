# RuleDSL MCP server reference

[Start with the one-cent demo](mcp_quickstart.md) for a guided first run.
The examples below use the general-purpose rule library. The USD demo has its
[own purchase rule](../examples/mcp_usd/rules/purchase_approval.ruledsl.txt)
and separate settings. The [purchase pilot](../examples/mcp_pilot/README.md) uses TRY.

[Install](#1-prerequisites) · [Start a server](#2-running-the-server) ·
[Connect a client](#3-claude-desktop-configuration) · [Test the connection](#5-e2e-smoke-client) ·
[Troubleshoot](#6-troubleshooting) · [Rule inputs](#7-declaring-a-rules-input-schema) ·
[Replay a decision](#9-replay-a-decision-without-an-ai-model)

Status: **EXPERIMENTAL** — not part of the release contract surface; no
ABI or compatibility promise; may change or be withdrawn without a major
engine version bump. Design contract: `docs/design/mcp_server_v0.md`.

Version pairing: **engine bundle v1.1.1**, **Python package 1.2.1**, and
**MCP package surface 0.2.0**. The Python package is pure Python; the engine
binary is never inside it.

For a runnable, fail-closed proof-of-value with one allowlisted rule id, strict
purchase fields, golden stdio acceptance cases, and a 2–4 week shadow-mode
operations checklist, use the
[`purchase_approval` MCP pilot pack](../examples/mcp_pilot/README.md).

> `pip install "ruledsl[mcp]"` installs the published 1.2.1 contract described
> here. The older Python package 1.1.1 used
> `manifest_version: 1`, declared no `input_schema`, returned failures as
> ordinary successful results instead of `isError`, and coerced
> `now_utc_ms`. Upgrade to 1.2.1 before following this guide.

> **"The agent invokes; the engine decides."** The MCP server is a thin,
> deterministic invocation boundary — the AI client picks which declared
> rule runs on which explicit input; every decision is produced by the
> engine and logged as a canonical, replayable record.

---

## 1. Prerequisites

- **Python 3.10+** with a **virtual environment**. Use a venv rather than
  the system Python: the `mcp` package pulls a modern dependency set
  (pydantic, starlette, …) that is known to conflict with Debian/Ubuntu
  distro-managed packages.

  The one-cent demo uses Python 3.11 or newer because its pinned `rpds-py` dependency requires it. The base packages support the following versions.

  | | Python | Why |
  |---|---|---|
  | `ruledsl` (binding + workbench) | **3.7+** | pure `ctypes`, no dependencies |
  | `ruledsl[mcp]` (this server) | **3.10+** | the `mcp` SDK's own floor |

  Package metadata can only state one floor, so the MCP requirement is
  enforced at startup instead: on an older interpreter `ruledsl-mcp` exits
  with a clear message rather than an import-time stack trace. The MCP SDK
  is required as `mcp>=2.0,<3`. That range is permission, not evidence: CI
  verifies exactly the versions in its matrix, pinned together with their
  transitive dependencies (`Tools/ci/constraints-mcp-<version>.txt`). Today
  that is `mcp==2.0.0`, which happens to be the entire 2.x line so far.

  **Install from PyPI — the primary user route.** The `[mcp]` extra installs
  the RuleDSL binding and workbench, the `ruledsl_mcp` server, the official
  `mcp` SDK, and the `ruledsl-mcp` console command. The wheel also carries
  an example rule library, so no checkout is required.

  ```bash
  # Linux
  python3 -m venv .venv
  . .venv/bin/activate
  python -m pip install "ruledsl[mcp]"
  ruledsl-mcp --print-example-rules
  ```

  ```powershell
  # Windows (PowerShell)
  py -3.11 -m venv .venv
  .\.venv\Scripts\Activate.ps1
  python -m pip install "ruledsl[mcp]"
  ruledsl-mcp --print-example-rules
  ```

  **Install from a checkout — the developer/source alternative.** Use this
  route when changing or inspecting the Python sources. Put
  `bindings/python` on `PYTHONPATH` (it provides both `ruledsl` and
  `ruledsl_mcp`) and install the MCP SDK directly.

  ```bash
  git clone https://github.com/axiom-foundry/RuleDSL-SDK.git
  cd RuleDSL-SDK
  python3 -m venv .venv
  . .venv/bin/activate
  python -m pip install "mcp>=2.0,<3"
  export PYTHONPATH="$PWD/bindings/python"
  ```

  ```powershell
  git clone https://github.com/axiom-foundry/RuleDSL-SDK.git
  cd RuleDSL-SDK
  py -3.11 -m venv .venv
  .\.venv\Scripts\Activate.ps1
  python -m pip install "mcp>=2.0,<3"
  $env:PYTHONPATH = "$PWD\bindings\python"
  ```

  The source rule library is `rules/`, and the source server entry point is
  `python -m ruledsl_mcp.server`.

- **The engine library** (`ruledsl_capi.dll` on Windows,
  `libruledsl_capi.so` on Linux) from a **release bundle**: download
  `RuleDSL-SDK-v1.1.1` for your platform and verify hashes first —
  `SHA256SUMS.txt` is authoritative (see `docs/distribution.md`):

  ```bash
  # Linux
  sha256sum --ignore-missing -c RuleDSL-SDK-v1.1.1-linux-x86_64.SHA256SUMS.txt
  ```

  ```powershell
  # Windows (PowerShell): compute, then compare against the .SHA256SUMS.txt value
  Get-FileHash .\RuleDSL-SDK-v1.1.1-windows-x86_64.zip -Algorithm SHA256
  Get-Content .\RuleDSL-SDK-v1.1.1-windows-x86_64.SHA256SUMS.txt
  ```

  Then use the library from the bundle's `bin/`. When a rule catalog mixes AXBC3 and AXBC4, the Python 1.2.1 MCP server reports the first compiled rule's schema in `engine_info.bytecode_schema_version`. Use `ruledslc verify` or the binding's compatibility query to identify the profile of a particular artifact.

- **A rule library**: a directory holding `manifest.json` plus the rule
  files it declares. The published wheel includes an example; print its
  location with `ruledsl-mcp --print-example-rules`. In a source checkout
  the canonical library is `rules/`. The discovery helper is information
  only — `--rules` itself always stays explicit.

---

## 2. Running the server

All three flags are **required and explicit** — the server never chooses
a rules directory, log file, or engine library on its own (explicit-input
policy; the same reason `now_utc_ms` is a mandatory parameter):

```bash
# Linux - installed from PyPI
RULES_DIR="$(ruledsl-mcp --print-example-rules)"
ruledsl-mcp \
    --rules "$RULES_DIR" \
    --decision-log /path/to/decisions.jsonl \
    --engine-lib /path/to/bundle/bin/libruledsl_capi.so
```

```powershell
# Windows (PowerShell) - installed from PyPI
$RulesDir = ruledsl-mcp --print-example-rules
ruledsl-mcp `
    --rules $RulesDir `
    --decision-log C:\path\to\decisions.jsonl `
    --engine-lib C:\path\to\bundle\bin\ruledsl_capi.dll
```

For the developer/source alternative, run the module from the checkout with
`PYTHONPATH` set as in §1 and use `--rules ./rules`:

```bash
python -m ruledsl_mcp.server \
    --rules ./rules \
    --decision-log /path/to/decisions.jsonl \
    --engine-lib /path/to/bundle/bin/libruledsl_capi.so
```

**What success looks like:** the server prints *nothing* — it speaks MCP
over **stdio** and waits for a client (Claude Desktop, an agent runtime,
or the smoke client below) to spawn and drive it. It is not used
interactively. To see it work end to end right now, run the smoke client
(§5): a series of `ok` lines and a `PASS decision_hash=…`.

Note the module form: the package uses relative imports, so invoking
`server.py` as a bare script will fail.

---

## 3. Claude Desktop configuration

If you ran the [one-cent demo](mcp_quickstart.md), open
`.venv/ruledsl-usd/client.json` from the extracted SDK folder.
It contains absolute paths for the USD rule. Copy its `ruledsl_usd` entry
into the `mcpServers` object in `claude_desktop_config.json`, keeping any
existing entries. If the client has no settings yet, you can use the entire
JSON object. Restart the client and try the [sample question](mcp_quickstart.md#try-it-with-your-ai-assistant).
Keep the extracted folder in place. Successful calls append the input and decision
to `.venv/ruledsl-usd/decisions.jsonl`. Remove the entry before deleting the folder.

For a manual setup with the packaged example library, use the following template.

For the primary PyPI installation, first run
`ruledsl-mcp --print-example-rules`, then place the printed absolute path in
`--rules`:

```json
{
  "mcpServers": {
    "ruledsl": {
      "command": "/path/to/.venv/bin/ruledsl-mcp",
      "args": [
        "--rules", "/path/printed/by/ruledsl-mcp",
        "--decision-log", "/path/to/decisions.jsonl",
        "--engine-lib", "/path/to/libruledsl_capi.so"
      ]
    }
  }
}
```

On Windows, `command` is `...\\.venv\\Scripts\\ruledsl-mcp.exe` and the paths use
backslashes (escaped in JSON).

For the developer/source alternative, use `command:
"/path/to/.venv/bin/python"`, prefix the arguments with
`"-m", "ruledsl_mcp.server"`, point `--rules` at the checkout's
`rules/`, and set `PYTHONPATH` to the checkout's `bindings/python`.

---

## 4. What a real session looks like

This historical example shows an AI client calling the server over MCP JSON-RPC/stdio
with the v1.0.2 release engine. The current quickstart uses v1.1.1.

```
[handshake ok]   server=ruledsl-mcp | protocol=2024-11-05
[tools/list ok]  ['engine_info', 'evaluate_case', 'list_rules']   <- exactly 3, closed list
[engine_info ok] engine=1.0.2 abi=1 schema=mcp_decision_record_v1 (read at runtime, no drift)
[list_rules ok]  ['allow_small', 'block_extreme', 'velocity_limits'] + each rule's input_schema
[evaluate #1 ok] DECLINE - block_extreme - hash=e1e99393ea54ee31...
[evaluate #2 ok] record-identical=True
[reserved ok]    isError=true server/2/SRV_RESERVED_FIELD  field=fields.now_utc_ms
[typed ok]       isError=true server/6/SRV_SCHEMA_VIOLATION field=fields.amount
                 (amount was the STRING "30000" - refused, not evaluated)
[decision-log]   2 lines, byte-identical=True, canonical JSONL
```

Note the second rejection. `"30000"` is not a rounding problem: the shipped
v0.9 engine compares across types silently, so an unvalidated string matches
no threshold and falls through to whatever rule catches everything — a wrong
decision that looks like a normal one. It never reaches the engine now, and
nothing is written to the log.

The same scenario (`block_extreme`, `{"amount": 30000.0}`,
`now_utc_ms=1700000000000`) produces decision_hash
`e1e99393ea54ee315439861eacb0de7cbfb9410bfb99627f03f7121fb3f921cd`
on a Windows local build and on a Linux downloaded release engine — and
matches the hash produced by the GUI workbench for the same case. Three
surfaces (GUI, MCP, replay tooling), one set of bytes.

---

## 5. E2E smoke client

The package carries a dependency-free (stdlib-only) JSON-RPC/stdio client
that spawns the real server and asserts the v0 contract: handshake,
closed 3-tool list, byte-identical decision records for identical calls,
and the reserved-field rejection. Exit code 0 = PASS.

```bash
# Installed from PyPI; the packaged rules and installed wrapper are discovered
python -m ruledsl_mcp.smoke \
    --engine-lib /path/to/libruledsl_capi.so
```

For the developer/source alternative, keep `PYTHONPATH` set as in §1 and
pass the checkout rule library explicitly:

```bash
python -m ruledsl_mcp.smoke \
    --engine-lib /path/to/libruledsl_capi.so \
    --rules ./rules
```

`Tools/mcp_demo/smoke_client.py` is the historical entry point and still
works from a checkout; it simply delegates here. With the 1.2.1 package,
`--rules` and `--wrapper` can both be omitted: the packaged example library
and the installed `ruledsl` wrapper are found automatically. CI runs both routes on every PR
(`verify-mcp-python` job) against the shipped release engine — downloaded
from Releases and hash-verified first — so the transport path is covered
end to end against the same binaries users run, not just at handler
level, and the packaged example library is byte-compared against the
repository's canonical `rules/` so the two can never drift.

---

## 6. Troubleshooting

For the one-cent demo, first check that the terminal is in the extracted folder containing
`Tools` and `examples`. If Windows cannot find `python`, use `py -3 -m venv .venv` with
64-bit Python 3.11 or newer. If Linux cannot create the environment, install your
distribution's Python venv support. A network connection to PyPI and GitHub is required
for the first run. If a checksum differs, stop and check the [release files](https://github.com/axiom-foundry/RuleDSL-SDK/releases/tag/v1.1.1).

| Symptom | Meaning | Fix |
|---|---|---|
| server starts and prints nothing | expected — MCP servers are silent on stdio until a client connects (§2) | verify with `python -m ruledsl_mcp.smoke` |
| error `engine/4 AX_ERR_MISSING_NOW_UTC_MS` | `now_utc_ms` omitted — it is always required, even for rules that never read the clock | pass explicit epoch milliseconds |
| error `server/2 SRV_RESERVED_FIELD` | `fields` contains the key `now_utc_ms` | remove it from `fields`; the clock travels only as the top-level parameter |
| error `server/1 SRV_UNKNOWN_RULE_ID` | rule id not in the manifest (files on disk are invisible unless declared) | check `list_rules`; add the rule to the manifest |
| error `server/3 SRV_FIELDS_TOO_LARGE` | a declared bound exceeded: >64 fields, >128-byte name, >4 KiB string, >64 KiB total, or a `rule_id` over 128 bytes | send the case the rule actually needs |
| error `server/4 SRV_UNSAFE_FIELD_VALUE` | a value the engine cannot receive faithfully: NUL in a string, an integer beyond ±(2^53−1), text with no UTF-8 form (a lone surrogate), or a nested object/array | pass identifiers as strings; flatten the case |
| error `server/5 SRV_FIELD_NAME_INVALID` | a field name that is empty, not a string, or contains NUL | fix the key |
| error `server/6 SRV_SCHEMA_VIOLATION` | `fields` does not match the rule's `input_schema` — wrong type, undeclared key, missing required key, or a bound violated | call `list_rules` and satisfy that rule's schema; `field` in the error names the offender |
| error `server/7 SRV_NOW_UTC_MS_NOT_INTEGER` | `now_utc_ms` is numeric but not a valid whole millisecond: fractional, beyond 2^53−1, or negative | send whole epoch milliseconds at or after 1970. `1700000000000.0` is accepted and normalized to the integer `1700000000000`, so both spellings log the same record |
| error `server/8 SRV_INTERNAL` | a server invariant was violated — not your input | report it; the message names the invariant |
| error `server/9 SRV_UNKNOWN_ARGUMENT` | an argument the tool does not declare (often a typo) | check the spelling against the tool's `inputSchema` |
| error `engine/5 AX_ERR_NOW_UTC_MS_NOT_NUMBER` | `now_utc_ms` sent as a string | send a JSON integer; it is never coerced |
| error `engine/1 AX_ERR_INVALID_ARGUMENT`, `field: "fields"` | `fields` sent as a JSON-encoded **string** instead of an object. Some clients do this by habit; the transport SDK would parse it back into an object, so the server checks the raw argument first | send a real JSON object |
| error `engine/1 AX_ERR_INVALID_ARGUMENT`, `field: "rule_id"` | `rule_id` missing, empty, or not a string | send a rule id from `list_rules` |
| server exits at startup: sha256 mismatch | a rule file does not match its manifest hash — fatal by design, no partial serving | restore the file or update the manifest deliberately |
| server exits at startup: `manifest_version` missing/unknown | manifest format not recognized — the server never guesses | use `"manifest_version": 2` (v1 is refused: it has no `input_schema`) |
| server exits at startup: rule entry must declare … `input_schema` | manifest v2 requires an input contract per rule | see §7 |
| server exits at startup: unsupported keyword in `input_schema` | an unknown keyword is fatal, never ignored — otherwise a constraint would look enforced when it is not | use only the keywords in §7 |
| server exits: "requires Python 3.10+" | the MCP server needs 3.10+ (the `mcp` SDK's floor); the base binding works on 3.7+ | create the venv with a newer interpreter |
| `ModuleNotFoundError: ruledsl` or `ruledsl_mcp` | the 1.2.1 package is not installed, or the source checkout is not on `PYTHONPATH` | install with `python -m pip install "ruledsl[mcp]"`; for the developer/source route, set `PYTHONPATH=<RuleDSL-SDK>/bindings/python` |
| `ModuleNotFoundError: mcp` | the MCP SDK is not in this venv | `pip install "mcp>=2.0,<3"` |
| `attempted relative import` | server started as a bare script | use `python -m ruledsl_mcp.server` |
| `manifest_version` refused, or `isError` never appears | you may be running 1.1.1, which speaks the previous contract | run `python -m pip install --upgrade "ruledsl[mcp]"` and verify `python -c "import importlib.metadata as m; print(m.version('ruledsl'))"` reports 1.2.1 |

---

## 7. Declaring a rule's input schema

Every rule in `manifest.json` must declare the shape of the case it accepts.
This is the step that did not exist before, and it is the one that stops a
type mistake from becoming a wrong decision.

```json
{
  "manifest_version": 2,
  "rules": {
    "allow_small": {
      "file": "allow_small.ruledsl.txt",
      "sha256": "55652608…",
      "version": "1.0.0",
      "input_schema": {
        "type": "object",
        "additionalProperties": false,
        "required": ["amount"],
        "properties": {
          "amount": {"type": "number", "minimum": 0}
        }
      }
    }
  }
}
```

Declare **every field the rule reads**, and mark it `required`. A field a
rule references but the case omits is a runtime error deep inside the
engine; declared required, it is a clear rejection naming the field before
anything runs.

Supported keywords:

| Where | Keyword | Notes |
|---|---|---|
| root | `type` | required, must be `"object"` |
| root | `properties` | required |
| root | `required` | array of names that appear in `properties` |
| root | `additionalProperties` | absent or `false`; the closed world is the contract |
| field | `type` | **required**: `number`, `integer`, `string`, `boolean`, `null`, or a list |
| field | `enum` | non-empty array of allowed scalars |
| field | `minimum` / `maximum` | numeric fields only |
| field | `minLength` / `maxLength` | string fields only |
| both | `description` | informational |

Three rules that are easy to trip over:

- **An unknown keyword is a fatal startup error.** `pattern`, `format`,
  `nullable` and friends are not silently ignored — a constraint that looks
  enforced but is not is worse than no constraint. (`pattern` is excluded
  deliberately: regex semantics differ between languages, and the manifest
  is a hashed cross-language artifact.)
- **`object` and `array` field types are refused.** They cannot cross the
  engine's value boundary, so a schema promising them would promise
  something the engine can never accept.
- **`integer` accepts `2000` and `2000.0`, rejects `2000.5`.** JSON draws no
  int/float distinction on the wire. `number` accepts both and rejects
  `true` — a boolean is not a number here.

Because the manifest is hashed and `engine_info` reports its
`manifest_sha256`, these schemas are tamper-evident for free: there is no
second artifact to verify.

---

## 8. What the decision log is, and is not

`--decision-log` writes one canonical JSON line per successful evaluation.

**It guarantees:** the `fields` and `now_utc_ms` in a written record are
exactly what the engine evaluated. Values that would reach the engine
altered are refused before evaluation, so a record cannot describe an input
other than the one that produced the decision.

**It is not an audit ledger.** There is no writer lock or sequence number
(so concurrent writers can interleave and their order cannot be
reconstructed afterwards), no `fsync` (a crash can leave a partial line), no
request id, principal or tenant, no hash over the whole record and no chain
between records, no entry for failed calls, no PII redaction, and no size or
rotation limit. Treat the file as evidence *of a decision*, not as a system
of record. See `docs/design/mcp_server_v0.md` §4.1.

---

## 9. Replay a decision without an AI model

Suppose your spending limit has changed. Why did the original $5,000.01
printer request go to review? For this approved supplier, the price exceeded
the [original limit](../examples/mcp_usd/rules/purchase_approval.ruledsl.txt)
of 500,000 cents by one cent. The [saved record](../site/mcp/records.json)
shows `amount_minor` of `500001` and the matching rule, `review_above_pilot_limit`.

1. **Save what you ran.** Keep the successful decision record, the rule files
   and their manifest, the engine binary, the Python and MCP packages and the
   evaluation settings. A hash alone cannot restore a rule.
2. **Restore the original policy.** Start the same server version with the
   original rule library and matching engine and ABI. Write to a separate log.
   The server compiles the rules at startup.
3. **Replay the request.** Call `evaluate_case` with the recorded `rule_id`,
   `fields` and `now_utc_ms`. Compare the complete returned record with the
   original, including `rule_sha256`, `bytecode_sha256` and the decision.
   The `decision_hash` covers only the decision payload.

The [local demo](mcp_quickstart.md#run-it-locally) checks all five saved
records without an AI account. A match confirms what the engine returned for
those inputs. Check separately that the agent chose the right rule and extracted
the intended values. See the [determinism contract](contracts/determinism_contract_v1_0.md)
for supported platforms and evaluation conditions.

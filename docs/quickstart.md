# Quickstart (5-Min Customer Evaluation)

This guide assumes you are at the repository root.

## What is included in this public repo

- `include/axiom/`: public C SDK headers
- `docs/`: integration, ABI, ownership, replay, and operational docs
- `examples/c/minimal_eval.c`: compile-time and runtime integration example
- `MANIFEST.txt` and `VERSION.txt`: package inventory and SDK version marker

## How evaluation works

This repository publishes the SDK surface (headers + docs + sample code).

Redistributable binaries are available as the **release bundle** (`.zip`) attached to the [GitHub Releases](https://github.com/axiom-foundry/RuleDSL-SDK/releases) page. The bundle includes `ruledsl_capi.dll`, `ruledsl_capi.lib`, and the `ruledslc` compiler.

## Prerequisites

### Windows

- Visual Studio 2022 Build Tools (or full Visual Studio)
- x64 Developer Command Prompt

### Linux

- `gcc` or `clang`
- standard C runtime/linker toolchain

## Build (SDK binaries ship under `bin/`)

### Windows (Developer Command Prompt)

```bat
cl /nologo /W4 /std:c11 /I include examples/c/minimal_eval.c /link /LIBPATH:bin ruledsl_capi.lib /OUT:minimal_eval.exe
```

If runtime reports a missing DLL:
- SDK distribution may be static (`.lib`) or dynamic (`.dll` + import lib).
- When using dynamic linkage, ensure required DLLs are reachable at runtime.
- Typical local run setup from repo root: `set PATH=%CD%\bin;%PATH%`

### Linux (gcc)

```bash
gcc -std=c11 -O2 -Wall -Wextra -I include examples/c/minimal_eval.c -L bin -lruledsl_capi -o minimal_eval
```

### Linux (clang)

```bash
clang -std=c11 -O2 -Wall -Wextra -I include examples/c/minimal_eval.c -L bin -lruledsl_capi -o minimal_eval
```

### Debian 12 and the v1.1.0 command-line compiler

The published x86_64 engine library works with Debian 12's stock C++ runtime.
The standalone compiler in that release requires the newer `GLIBCXX_3.4.32` symbol.
For the CLI, install Python 3, CA certificates and `zstd`, then run these commands
from the unpacked SDK. Use a new directory for the two user-local GCC libraries.

```bash
curl -fsSLO https://raw.githubusercontent.com/axiom-foundry/RuleDSL-SDK/6eb1b20129c3f1f5de4a42ad24fc2101e385c07d/Tools/release_bundle/install_cli_runtime.py
python3 install_cli_runtime.py "$PWD/ruledsl-cli-runtime"
LD_LIBRARY_PATH="$PWD/ruledsl-cli-runtime" ./bin/ruledslc compile examples/01_risk_scoring/rules.rule -o rules.axbc --lang 0.9 --target axbc3
LD_LIBRARY_PATH="$PWD/ruledsl-cli-runtime" ./bin/ruledslc verify rules.axbc
```

The helper checks both conda-forge package digests. The two environment assignments apply only to the CLI processes.
Applications using the shipped C, Python or C# bindings can use the system libraries directly.

## Compile a rule to bytecode

Turn a rule into deterministic bytecode with the bundled `ruledslc` compiler (the `minimal_eval`
program loads this `.axbc` and evaluates it):

```text
ruledslc compile examples/01_risk_scoring/rules.rule -o rules.axbc --lang 0.9 --target axbc3
```

## Run

Windows:

```text
minimal_eval.exe rules.axbc
```

Linux:

```text
./minimal_eval rules.axbc
```

## Expected output (sample)

```text
RuleDSL/1.1.0 (abi=1)
Decision: matched=1 action_type=0
DETERMINISTIC_OK
```

## Python / C# (No Compilation Needed)

If you prefer Python or C#, skip the C build steps and use the ready-made bindings:

```
# Python
cd bindings/python/examples
python quick_test.py path/to/ruledsl_capi.dll

# C#
cd bindings/csharp/examples
# Copy ruledsl_capi.dll into the directory, then:
dotnet run
```

See [`bindings/python/README.md`](../bindings/python/README.md) and [`bindings/csharp/README.md`](../bindings/csharp/README.md) for full documentation.

## Troubleshooting

- `bin/` missing: download the release bundle from [GitHub Releases](https://github.com/axiom-foundry/RuleDSL-SDK/releases) and extract the binaries.
- Bytecode path error: verify `<bytecode.bc>` exists and is readable.
- Architecture mismatch: use matching x64 toolchain and x64 libraries.
- Runtime loader errors: add SDK runtime directory to `PATH` (Windows) or `LD_LIBRARY_PATH` (Linux).
- Replay verification is an **offline** step, not a runtime feature — there is nothing to enable in the build. Compare production/audit `replay_proof` decision records with the bundled `Tools/replay_proof/verify_replay_proof.py --strict` (Python 3); see [`replay_contract.md`](replay_contract.md).

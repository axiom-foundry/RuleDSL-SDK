# 02 Threshold Gate

This example demonstrates a threshold gate pattern: transactions above a hard limit are declined, those in a "gate zone" are reviewed, and low-value transactions are allowed.

The test evaluates `amount=700`, which falls in the review zone (500-1000).

## Commands

Compile and verify the rule (any platform):

```text
ruledslc compile rules.rule -o rules.axbc --lang 0.9 --target axbc3 --emit-manifest compile_manifest.json
ruledslc verify rules.axbc
```

Build and run — Linux/macOS (gcc or clang):

```bash
cc -std=c11 -I ../../include main.c -L ../../bin -lruledsl_capi -o threshold_eval
LD_LIBRARY_PATH=../../bin ./threshold_eval rules.axbc
```

Build and run — Windows (MSVC):

```powershell
cl /nologo /W4 /I ..\..\include main.c /link /LIBPATH:..\..\bin ruledsl_capi.lib /OUT:threshold_eval.exe
.\threshold_eval.exe rules.axbc
```

Expected output:

```text
ACTION=REVIEW
RESULT=OK
```

## Exact spending limit (native SDK 1.1.0)

The companion policy `exact_minor_units.rule` uses integer kuruş and selects `exact_comparisons;` on its first line after the comment. Compile it with the CLI or pass the same source to the binding.

```text
ruledslc compile exact_minor_units.rule -o exact_minor_units.axbc
ruledslc verify exact_minor_units.axbc
```

The verifier reports `AXBC=4` and `LANG=0.10`. Evaluate with an `amount_minor` input.

| TRY amount | Integer kuruş | Action |
| --- | ---: | --- |
| 9,999,999.99 | 999999999 | ALLOW |
| 10,000,000.00 | 1000000000 | ALLOW |
| 10,000,000.01 | 1000000001 | REVIEW |

With the Python binding installed, run this from the example directory inside the extracted bundle.

```python
import os
from pathlib import Path
from ruledsl import RuleDSL

library = "ruledsl_capi.dll" if os.name == "nt" else "libruledsl_capi.so"
with RuleDSL(str((Path("../../bin") / library).resolve())) as engine:
    policy = engine.compile(Path("exact_minor_units.rule").read_text(encoding="utf-8"))
    for amount in (1_000_000_000, 1_000_000_001):
        print(amount, engine.evaluate(policy, {"amount_minor": amount}).action)
```

Use decimal-to-minor-unit conversion in the host and keep integer values and intermediates within ±(2^53 − 1). Recompile a policy after adding the directive. [Profile and migration details](../../docs/compatibility_matrix.md)

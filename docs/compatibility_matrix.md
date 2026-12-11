# RuleDSL compatibility matrix

| Compiler | Source profile | Bytecode | Engine ABI | Earliest runtime |
| --- | --- | --- | --- | --- |
| 1.0.x or 1.1.0 | 0.9 (default) | AXBC3 | 1 | 1.0.0 |
| 1.1.0 | 0.10 (exact comparisons) | AXBC4 | 1 | 1.1.0 |

## Choosing a profile

Unmarked source uses the original numeric comparison tolerance. Native SDK 1.1.0 can still compile it and evaluate historical AXBC3 artifacts.

For exact numeric thresholds, start the source with `exact_comparisons;` before the first rule, or compile with `--lang 0.10` or `--target axbc4`. The choice travels with the compiled artifact. The six comparison operators and numeric `in` compare the represented finite binary64 values directly. A v1.0.x runtime rejects the new bytecode during compatibility checking.

For money, convert the input to integer minor units using the application's decimal and rounding rules. Keep the inputs and all integer intermediates in the range −9,007,199,254,740,991 through +9,007,199,254,740,991. Arithmetic still uses binary64, so, for example, `0.1 + 0.2` and `0.3` can represent different values. The profile covers explicit comparisons and list membership. Division and implicit truth tests keep their established near-zero behavior. [Threshold example](../examples/02_threshold_gate/)

## Verifying an artifact

Run `ruledslc verify` and check for `STATUS=OK`. In an integration, call `ax_check_bytecode_compatibility` with the intended runtime before evaluation. Its result includes the artifact's bytecode version and language profile. [Compiler contract](compiler/ruledslc_contract.md)

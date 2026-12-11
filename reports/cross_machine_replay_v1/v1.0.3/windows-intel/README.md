# Intel Xeon on Windows Server 2022

On 11 December 2026, the published v1.0.3 Windows DLL produced six matching reference outputs on an Intel Xeon Platinum 8573C running Windows Server 2022 Datacenter (build 20348). Three fresh Python processes each called the native DLL for the same two fixed cases. Combined with the [original eight-host capture](../), the totals are **276 matching output files, 138 fresh processes and 9 x86_64 hosts**.

| Case | Expected result | Intel + Windows |
| --- | --- | --- |
| DET-001 | Status 0, 60-byte ALLOW decision | 3/3 byte-for-byte matches |
| DET-003 | Status 10, 29-byte diagnostic for invalid options | 3/3 byte-for-byte matches |

All three decision records also passed the strict replay check against the original AMD Windows record. Each process exercised the three v1.0.3 patch checks. The released Windows ZIP has SHA-256 `34c9bd1e3ea3a8029b4b1a90ddae08059f4486f08ae0a2f5f12d59cb9856f5af`. The loaded DLL has SHA-256 `e454a52f1259cde2cee7e02a4cbfb0063066fbf78944e8adfcd2b3f37c8d1702`. [Release downloads](https://github.com/axiom-foundry/RuleDSL-SDK/releases/tag/v1.0.3)

Four standard GitHub Windows runners reported their CPU vendor, model and OS build. The workflow ran the cases on every allocation that reported an Intel Xeon and Windows Server 2022 build 20348. Slot 1 met both conditions. Slots 2–4 reported AMD processors and contributed hardware inventories only. The four original ZIP archives and their GitHub artifact digests are retained here. The original eight hosts keep their published counts. [Workflow source](https://github.com/axiom-foundry/RuleDSL-SDK/blob/1317a1ad46b9dbdf270832dea8566e06a5ccc0bd/.github/workflows/windows-intel-replay.yml) · [Completed run](https://github.com/axiom-foundry/RuleDSL-SDK/actions/runs/48847844427) · [GitHub receipt](github-run.json)

## Recompute the combined result

From this directory in a repository checkout, use Python 3.12 or later and GNU coreutils. The verifier reads the original eight-host capture from the parent directory and the four new archives from `artifacts/`. It validates the conditions for including each host, the release and input hashes recorded by the capture, the return codes, every output byte, and the strict replay records. All operations run offline.

```sh
sha256sum --strict --check SHA256SUMS.txt
python3 verify_combined.py > replayed.json
diff -u summary.json replayed.json
```

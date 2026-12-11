# RuleDSL v1.0.3 cross-machine replay

On 11 December 2026 the official release archives produced 270 matching output files in 135 fresh processes on 8 x86_64 hosts. The two test cases use the public July 2026 reference corpus. Counts below describe these cases and measured environments.

| Processor | Operating system | Host | Allocations | Fresh processes | Matching outputs |
| --- | --- | --- | ---: | ---: | ---: |
| AMD EPYC 7763 | Windows Server 2022 | GitHub Actions | 1 | 3 | 6/6 |
| AMD EPYC 9V45 | Debian 12 container | GitHub Actions | 1 | 12 | 24/24 |
| AMD EPYC 9V45 | Ubuntu 24.04.5 LTS container | GitHub Actions | 1 | 12 | 24/24 |
| AMD EPYC 9V74 | Debian 12 container | GitHub Actions | 2 | 24 | 48/48 |
| AMD EPYC 9V74 | Ubuntu 24.04.5 LTS container | GitHub Actions | 2 | 24 | 48/48 |
| Intel Core i5-1235U | Fedora 45 | Local | 1 | 12 | 24/24 |
| Intel Xeon Platinum 8259CL | Ubuntu 24.04.5 LTS | AWS EC2 t3.small | 1 | 12 | 24/24 |
| Intel Xeon Platinum 8488C | Ubuntu 24.04.5 LTS | AWS EC2 c7i-flex.large | 1 | 12 | 24/24 |
| Intel Xeon Platinum 8573C | Debian 12 container | GitHub Actions | 1 | 12 | 24/24 |
| Intel Xeon Platinum 8573C | Ubuntu 24.04.5 LTS container | GitHub Actions | 1 | 12 | 24/24 |

A subsequent native Windows capture added an Intel Xeon Platinum 8573C. The combined result is 276 matching outputs in 138 processes on 9 hosts. [Additional raw captures and combined verifier](windows-intel/)

## What was compared

| Case | Status | Serialized result | SHA-256 |
| --- | ---: | --- | --- |
| DET-001 | 0 | 60 bytes, ALLOW decision | `f3714ba24ad7a84218874bff096eab721bd67bcd5641cd45d2973fd86d55c5e1` |
| DET-003 | 10 | 29 bytes, options size diagnostic | `9b0dd8f9caeadd8e6ed1fabd65305041bc5d518cbf5716f54178691d88727a65` |

For DET-001 each process serializes the C API decision fields using the public SDK format. For DET-003 the recorded bytes are the native error text before the terminal NUL. The verifier compares the numeric status independently. It compares every raw payload to the committed bytes and checks every DET-001 replay record against a common record in strict mode.

Every process also compiles and evaluates the finance example that updates `risk_score` and returns 95, checks integer and fractional exponent priorities, and exercises the compatibility query with a fully allocated result record. Its `patch.json` records the native binary and sample bytecode digests, returned outputs, rejected literals and status. These checks are additional to the 270 raw output files.

Two earlier EC2 acquisition attempts yielded no retained payloads. The counts include the two EC2 guests whose archives arrived and passed verification. Those guests ran Ubuntu natively. Four separate GitHub Linux allocations ran pinned Ubuntu and Debian images in sequence on their respective host kernels. Each Linux environment ran both locales, both time zones and three repetitions in separate processes. The Windows job ran the published DLL in three native processes. CPU names come from the guests. Provider labels and kernel or OS builds appear for every allocation in [summary.json](summary.json).

## Recompute from the archive

Download `observations.tar.gz`, `summary.json` and `SHA256SUMS.txt` from this directory. The following commands use Python 3 on Linux and also work with GNU tools on other systems.

```sh
sha256sum --check SHA256SUMS.txt
tar -xzf observations.tar.gz
(cd observations && sha256sum --quiet --check SHA256SUMS.txt)
PYTHONDONTWRITEBYTECODE=1 python3 observations/harness/Tools/replay_proof/paired/verify_hosts.py observations/corpus observations > replayed.json
diff -u summary.json replayed.json
```

The archive includes the raw observations, original GitHub artifact ZIPs and EC2 guest archives transferred through temporary private S3 objects. The verifier compares their contents and hashes to the extracted files. GitHub records the artifact digests. The local Fedora measurements and EC2 captures were collected by the project operator.

## Sources

- Native release, both archive checksum files and source manifests. [RuleDSL SDK v1.0.3](https://github.com/axiom-foundry/RuleDSL-SDK/releases/tag/v1.0.3)
- SDK commit `99ab0bf5cae1efb1b0219fa9938690f521f2a6e7`, native engine commit `42108aca6d1eb91e66f0c623e9d0bfcb01bf9539`. [Pinned public SDK source](https://github.com/axiom-foundry/RuleDSL-SDK/tree/99ab0bf5cae1efb1b0219fa9938690f521f2a6e7)
- Input bytecode, canonical input, options, reference output and expected status. [Pinned reference corpus](https://github.com/axiom-foundry/RuleDSL-SDK/tree/99ab0bf5cae1efb1b0219fa9938690f521f2a6e7/reports/determinism_v1_0/2026-07-11/windows-x64)
- Capture and verification tools at `1d9ca3596f67e174baeae738adce9cc12f512f8e`. [Workflow source](https://github.com/axiom-foundry/RuleDSL-SDK/blob/1d9ca3596f67e174baeae738adce9cc12f512f8e/.github/workflows/paired-distros.yml) · [Completed CI run](https://github.com/axiom-foundry/RuleDSL-SDK/actions/runs/48839585442)

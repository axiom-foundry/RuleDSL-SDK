# RuleDSL v1.1.0 release qualification

All 624 output files from four fixed reference cases matched byte for byte. We ran the published x86_64 packages in 156 fresh processes on 15 hosts. Every process also compiled 23 policy sources and reproduced the full decision records for 85 business scenarios.

[Customer guide and downloads](https://axiom-foundry.github.io/RuleDSL-SDK/qualification/) · [Machine-readable summary](summary.json) · [Native Linux receipt](records/linux.json) · [Native Windows receipt](records/windows.json)

## A one-cent decision

The policy uses the `exact_comparisons;` profile and receives whole USD cents. The service consuming the decision determines what to do with a `REVIEW` action.

| USD amount | Integer cents supplied | Decision |
| ---: | ---: | --- |
| 9,999,999.99 | 999,999,999 | ALLOW |
| 10,000,000.00 | 1,000,000,000 | ALLOW |
| 10,000,000.01 | 1,000,000,001 | REVIEW |
| 10,000,000.02 | 1,000,000,002 | REVIEW |

The two central rows contribute one binary record each to the four-case count. The other two reference cases are a legacy ALLOW decision and an expected options error with status 10. The 85 scenarios span the separate business suite and are counted once per process. [USD rule](runner/inputs/usd_spending_limit.rule) · [Business inputs and expected actions](runner/inputs/business.json) · [Reference decisions](runner/inputs/expected.json)

## Measured systems

| CPU model reported by the guest | Operating system | Hosts in row | Fresh processes |
| --- | --- | ---: | ---: |
| AMD EPYC 7763 | Debian 12 (container) | 1 | 12 |
| AMD EPYC 7763 | Ubuntu 24.04.5 LTS (container) | 1 | 12 |
| AMD EPYC 7763 | Windows Server 2022 | 2 | 6 |
| AMD EPYC 9V45 | Windows Server 2022 | 2 | 6 |
| AMD EPYC 9V74 | Windows Server 2022 | 2 | 6 |
| Intel Core i5-1235U | Fedora 45 | 1 | 12 |
| Intel Xeon 6973P-C | Debian 12 (container) | 1 | 12 |
| Intel Xeon 6973P-C | Ubuntu 24.04.5 LTS (container) | 1 | 12 |
| Intel Xeon 6975P-C | Debian 12 (container) | 2 | 24 |
| Intel Xeon 6975P-C | Ubuntu 24.04.5 LTS (container) | 2 | 24 |
| Intel Xeon Platinum 8259CL | Ubuntu 24.04.5 LTS | 1 | 12 |
| Intel Xeon Platinum 8370C | Windows Server 2022 | 1 | 3 |
| Intel Xeon Platinum 8488C | Ubuntu 24.04.5 LTS | 1 | 12 |
| Intel Xeon Platinum 8573C | Windows Server 2022 | 1 | 3 |

Four GitHub Linux guests each ran paired Ubuntu and Debian containers on the same kernel. Those four hosts appear in both distribution rows. Eight more GitHub guests ran native Windows Server 2022. Two AWS EC2 guests ran native Ubuntu in Stockholm and one workstation ran native Fedora. The host count uses distinct guest boot fingerprints and includes virtual machines. Linux used two locales (US English and Turkish), two time zones (UTC and Europe/Istanbul) and three repetitions per combination. Each Windows guest used three fresh processes.

On Debian 12 the engine and binding used stock Debian system libraries. Only the standalone `ruledslc` process used the two checksum-pinned GCC runtime libraries described in the [Debian quickstart](../../../docs/quickstart.md#debian-12-and-the-v110-command-line-compiler). Every environment compared bytecode compiled by the binding with bytecode from the shipped CLI. The Linux and Windows release archives have platform-specific native binaries. [Release identities and checksums](runner/inputs/release.json)

## Reproduce the checks

From a full SDK repository checkout containing this report, run the offline verifier with Python 3.12 or newer.

```text
python reports/cross_machine_replay_v1/v1.1.0/verify.py
```

It verifies the archived file digests, all 156 finance records, the four binary outputs in each process, the original strict replay proofs, the machine identities and both readable receipts. The raw files are committed with this report. [Captures](captures/) · [GitHub artifact digests, job IDs and EC2 acquisition receipts](provenance.json)

To execute the rules on your own machine, download and extract the [v1.1.0 evaluation bundle](https://github.com/axiom-foundry/RuleDSL-SDK/releases/tag/v1.1.0). Supply the directory containing `bin` and `bindings`, then a new output directory. The command writes two binary USD records and the full finance receipt.

```text
python reports/cross_machine_replay_v1/v1.1.0/replay_finance.py <extracted-bundle> my-results
```

On Debian 12, after installing the two CLI libraries in the quickstart, set `RULEDSL_CLI_RUNTIME` to their absolute directory for this command. The Python runner applies them only to the compiler subprocess.

## Acquisition history

The expectations were committed [before the cloud measurements](https://github.com/axiom-foundry/RuleDSL-SDK/tree/84dfdacd08b247d8d74f0b763652a2e185225b81/reports/cross_machine_replay_v1/v1.1.0/runner/inputs). The [initial GitHub run](https://github.com/axiom-foundry/RuleDSL-SDK/actions/runs/48862544889) exposed the Debian CLI dependency. Its partial results are excluded from all totals. All twelve jobs of the [completed GitHub run](https://github.com/axiom-foundry/RuleDSL-SDK/actions/runs/48863419365) are included, along with the original native Fedora and EC2 captures. The rule sources, reference files, evaluation code and published SDK binary hashes are the same for both acquisitions. The second harness adds the CLI-only runtime to Debian. The EC2 receipt records both guests terminated and their volumes, temporary transfer bucket and security group removed.

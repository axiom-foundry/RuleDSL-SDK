# RuleDSL v1.1.1 release qualification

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
| AMD EPYC 7763 | Debian 12 (container) | 2 | 24 |
| AMD EPYC 7763 | Ubuntu 24.04.5 LTS (container) | 2 | 24 |
| AMD EPYC 7763 | Windows Server 2022 | 2 | 6 |
| AMD EPYC 9V45 | Windows Server 2022 | 1 | 3 |
| AMD EPYC 9V74 | Debian 12 (container) | 1 | 12 |
| AMD EPYC 9V74 | Ubuntu 24.04.5 LTS (container) | 1 | 12 |
| AMD EPYC 9V74 | Windows Server 2022 | 4 | 12 |
| Intel Core i5-1235U | Fedora 45 | 1 | 12 |
| Intel Xeon 6975P-C | Debian 12 (container) | 1 | 12 |
| Intel Xeon 6975P-C | Ubuntu 24.04.5 LTS | 1 | 12 |
| Intel Xeon 6975P-C | Ubuntu 24.04.5 LTS (container) | 1 | 12 |
| Intel Xeon Platinum 8573C | Ubuntu 24.04.5 LTS | 1 | 12 |
| Intel Xeon Platinum 8573C | Windows Server 2022 | 1 | 3 |

Four Linux guests each ran an Ubuntu and a Debian container on one kernel. They each appear in two rows. Two more guests ran Ubuntu directly and eight ran Windows Server 2022. All fourteen guests ran on GitHub Actions. One workstation ran Fedora. The count uses distinct boot fingerprints and includes virtual machines. These results cover the listed samples.

Linux used US English and Turkish, UTC and Europe/Istanbul, and three new processes for each pairing. Windows ran three new processes per guest. The compiler and engine used the system C++ runtime in both containers, including Debian 12. Each process compared the USD bytecode compiled by the binding and the standalone compiler. [Release identities and checksums](runner/inputs/release.json)

## Reproduce the checks

From a full SDK repository checkout containing this report, run the offline verifier with Python 3.12 or newer.

```text
python reports/cross_machine_replay_v1/v1.1.1/verify.py
```

It verifies the archived file digests, all 156 finance records, the four binary outputs in each process, the original strict replay proofs, the machine identities and both readable receipts. The raw files are committed with this report. [Captures](captures/) · [GitHub artifact digests, job IDs and workstation receipt](provenance.json)

To execute the rules on your own machine, download and extract the [v1.1.1 evaluation bundle](https://github.com/axiom-foundry/RuleDSL-SDK/releases/tag/v1.1.1). Supply the directory containing `bin` and `bindings`, then a new output directory. The command writes two binary USD records and the full finance receipt.

```text
python reports/cross_machine_replay_v1/v1.1.1/replay_finance.py <extracted-bundle> my-results
```

## Acquisition history

We kept the rule sources, expected business decisions and reference records from v1.1.0 unchanged. We [pinned the new release and the test inputs](https://github.com/axiom-foundry/RuleDSL-SDK/tree/78d1f63a7a03d28512edb9b96520039bf3970837/reports/cross_machine_replay_v1/v1.1.1/runner/inputs) before the [GitHub run](https://github.com/axiom-foundry/RuleDSL-SDK/actions/runs/48882881998). The report includes every job from the first attempt and one local Fedora capture. GitHub recorded the digests for its fourteen archives. The workstation receipt is self-reported.

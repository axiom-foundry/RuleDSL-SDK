# Distribution Runbook

## Vendor flow (bundle build)

1. Review `docs/distribution/engine_source_sha.txt`, check out that exact private
   engine commit, verify `git rev-parse HEAD` matches it, and record the exact SDK
   `HEAD`. Do not use a branch, tag, or free-form ref as a substitute.
2. Build release binaries for engine and `ruledslc` from that checkout.
3. Run bundle assembly:

```powershell
pwsh Tools/release_bundle/build_bundle.ps1 `
  -EngineBin <engine-binary> `
  -CompilerBin <ruledslc-binary> `
  -EngineSourceSha <exact-lowercase-40-hex-engine-commit> `
  -SdkSourceSha <exact-lowercase-40-hex-sdk-commit> `
  -EngineImportLib <optional-import-lib> `
  -BundleType <Evaluation|Commercial> `
  -Out <bundle-dir>
```

4. Audit the assembled bundle:

```powershell
pwsh Tools/release_bundle/audit_bundle_layout.ps1 -BundleDir <bundle-dir>
```

5. Confirm `MANIFEST.json` and `TOOLCHAIN.txt` record the same full engine/SDK
   source SHAs, then publish the bundle with `manifests/HASHES.txt` as the
   authoritative hash record.

## Customer flow (verify then integrate)

1. Verify delivery hashes using `manifests/HASHES.txt`.
2. Confirm compiler identity via `ruledslc --version`.
3. Compile rules:

```text
ruledslc compile rules.rule -o rules.axbc --lang 0.9 --target axbc3
```

4. Verify bytecode:

```text
ruledslc verify rules.axbc
```

5. Evaluate through C API only after compatibility check:

- `ax_check_bytecode_compatibility(...)`
- then `ax_eval_bytecode(...)` (or equivalent evaluation entrypoint)

## If hash verification fails

- Stop immediately.
- Do not execute binaries from the bundle.
- Request a fresh distribution package.
- Provide vendor support with the mismatched path and computed hash.

## Compatibility matrix usage

- Use `docs/compatibility_matrix.md` as the source of truth for compiler/language/AXBC/ABI alignment.
- Treat unmatched versions as incompatible until a new matrix is published.

## Release Gate

- `verify` CI status check MUST be green on the candidate commit.
- `Tools/release_bundle/audit_bundle_layout.ps1` MUST pass on the final bundle.
- `manifests/MANIFEST.json` and `manifests/HASHES.txt` MUST be generated and included.
- The release-candidate packet (RC bundle + hashes) MUST be archived before announcement.
- Publish/announce only after all gate items above pass.

On a native release tag, `.github/workflows/publish-bundles.yml` waits for the Linux and Windows bundle jobs. Each job builds from the reviewed engine pin and exercises the packaged library and compiler. The publish job checks both archive checksum files and uploads the three archives and both checksum files to one GitHub Release. The platform workflows also support manual candidate builds.

## PyPI 1.2.1 operator flow

The release rule is **build once, publish the same bytes**. Never rebuild after
TestPyPI: the wheel and sdist uploaded to production PyPI must come from the
same immutable GitHub Actions artifact.

1. On `main`, manually run `pypi-rc-build.yml`. It performs the only release
   build, verifies package metadata and smoke checks, and logs the RC workflow
   run ID plus artifact ID. Preserve both IDs.
2. Run `pypi-publish.yml` with `target=testpypi` and those RC IDs. The fixed
   GitHub environment is `testpypi`. After upload, the separate
   `verify-testpypi-registry` job (which has no OIDC token permission) queries
   the TestPyPI 1.2.1 JSON endpoint with bounded retries. It requires exactly
   the expected wheel and sdist, compares TestPyPI's SHA-256 values with
   `RC_METADATA.json`, downloads and fully hashes both files, and installs the
   downloaded wheel in a clean virtual environment for `pip check`, imports,
   MCP 0.2.0, and console `--help` smoke checks. Only then does the job upload
   `TESTPYPI_VERIFICATION.json`. Preserve this successful workflow run ID.
   If registry propagation is delayed, rerun only the failed verification job;
   the already-successful TestPyPI upload job does not need to run again.
3. Run `pypi-publish.yml` with `target=pypi`, the **same** RC IDs, the successful
   TestPyPI publish run ID, and confirmation `publish-ruledsl-1.2.1`. The fixed
   GitHub environment is `pypi` and must require an authorized reviewer before
   its OIDC publish job may start.

Both publish paths download by exact artifact ID and reject a failed/wrong
workflow run, non-`main` source, repository mismatch, expired artifact, wrong
source commit or Git tree, version/metadata drift, extra files, unsafe ZIP
paths, and any wheel/sdist SHA-256 mismatch. The publisher receives only the
workspace-relative `pypi-publish-dist` directory, which must not preexist and
is populated with exactly the rehashed wheel and sdist. Production also
requires the exact run-attempt-bound post-registry receipt and rejects an
upload-time copy of `RC_METADATA.json` as insufficient evidence.

Trusted Publishing configuration lives outside this repository and cannot be
verified by these files. The expected TestPyPI pending-publisher identity is:

- owner: `axiom-foundry`
- repository: `RuleDSL-SDK`
- workflow: `pypi-publish.yml`
- environment: `testpypi`

Before using the production path, repository administrators must separately
confirm that the `pypi` environment is protected (required reviewers and only
the intended `main` deployment branch) and that the existing production PyPI
Trusted Publisher names `pypi-publish.yml` with environment `pypi`. This change
does not create or alter either environment or any PyPI/TestPyPI publisher.

### Completed 1.2.1 evidence

The [RC build](https://github.com/axiom-foundry/RuleDSL-SDK/actions/runs/48882190005) used source `2c0f387d5e17f9137e8b2749ff5e9570efc9d9d8` and created artifact `16571643854`. The [TestPyPI verification](https://github.com/axiom-foundry/RuleDSL-SDK/actions/runs/48882453224) and [production publication](https://github.com/axiom-foundry/RuleDSL-SDK/actions/runs/48882988440) used those same bytes. Both downloads from [PyPI](https://pypi.org/project/ruledsl/1.2.1/) matched the RC.

| File | SHA-256 |
| --- | --- |
| ruledsl-1.2.1-py3-none-any.whl | `6a0eac1a908b9527160755b91efd463e614994727925f7878f2d412dee0c7d99` |
| ruledsl-1.2.1.tar.gz | `6499a90f95e7cb042c037a8cbef027b395167943b7de8ccb0e46b255a28581b6` |

### Completed 1.2.0 evidence (2026-08-03)

The operator flow above remains the reusable procedure. Its completed 1.2.0
execution is recorded by these immutable identities:

- source `837ae3062d666c5e3ef0711966eb8f95605412e5`, tree
  `dced7670cd80107cf320a5aa5734106f41960f99`;
- RC run/artifact `30834024674` / `8864078716`;
- TestPyPI run/receipt artifact `30838714829` / `8866047202`, receipt JSON
  SHA-256 `215faaa10b1c0e54042e4612dde17a1d7e3453f3287e2ef6a87768e46758fd71`;
- production run `30841726760` and
  <https://pypi.org/project/ruledsl/1.2.0/>.

Production contains exactly the RC/TestPyPI wheel and sdist: wheel SHA-256
`458bc6250fc973369ce68a3b2e90305bf34c88f2e9763001668f5d8eedbc8393`
and sdist SHA-256
`6af3c15896a7dd2789b4df162ed4ac222aa90d5aa0d4bdd16bafc46acde91730`.
The rendered README and clean-venv smoke checks passed. No tag or GitHub
Release was created; the engine/binary bundle remains v1.0.2.

## References

- `docs/distribution/bundle_standard.md`
- `docs/distribution/customer_verification.md`
- `docs/compatibility_matrix.md`
## Release checklist (minimal)

Before pushing a final tag (e.g., v1.0.0):

- Governance: PR-only + squash-only + required status check `verify` (strict) is active (see `docs/evidence/governance_snapshot_*.json`).
- Deterministic bundle: `MANIFEST.json` and `HASHES.txt` are byte-identical across two local bundle builds from the same commit.
- CI release validation: the `bundle-linux` workflow produces the release artifact set (`<prefix>.tar.gz`, `<prefix>.zip`, `SHA256SUMS.txt`) and `audit_bundle_layout.ps1` passes on the assembled bundle.

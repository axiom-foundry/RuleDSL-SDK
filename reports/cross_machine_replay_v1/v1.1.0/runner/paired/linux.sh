#!/usr/bin/env bash
# Run from a workflow checkout. CORPUS and BUNDLE_DIR point to verified inputs.
set -euo pipefail
: "${CORPUS:?}" "${BUNDLE_DIR:?}" "${OUT:?}"
tools_dir="$(cd "$(dirname "$0")/.." && pwd)"
export SNAPSHOT=20261210T000000Z
mkdir -p "$OUT"
python3 "$tools_dir/paired/runtime.py" "$OUT/runner.json"
for distro in ubuntu debian; do
    BASE_IMAGE=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$tools_dir/paired/images.json" "$distro")
    export BASE_IMAGE
    docker pull --platform linux/amd64 "$BASE_IMAGE"
    mkdir "$OUT/$distro"
    docker run --rm --platform linux/amd64 \
        -e GITHUB_SHA -e GITHUB_RUN_ID -e GITHUB_RUN_ATTEMPT -e GITHUB_JOB -e BASE_IMAGE -e SNAPSHOT \
        -v "$tools_dir/../../../../Tools/release_bundle/install_cli_runtime.py:/install-cli-runtime.py:ro" \
        -v "$tools_dir:/tools:ro" -v "$CORPUS:/corpus:ro" -v "$BUNDLE_DIR:/bundle:ro" \
        -v /etc/ssl/certs/ca-certificates.crt:/tmp/ca.crt:ro -v "$OUT/$distro:/out" \
        "$BASE_IMAGE" bash /tools/paired/container.sh
done

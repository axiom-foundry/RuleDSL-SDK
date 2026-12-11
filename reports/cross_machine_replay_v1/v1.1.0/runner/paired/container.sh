#!/usr/bin/env bash
set -euo pipefail
. /etc/os-release
case "$ID:$VERSION_ID" in
    ubuntu:24.04)
        for suite in noble noble-updates noble-security; do
            echo "deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://snapshot.ubuntu.com/ubuntu/$SNAPSHOT/ $suite main"
        done > /tmp/pinned.list ;;
    debian:12)
        echo "deb [signed-by=/usr/share/keyrings/debian-archive-keyring.gpg] https://snapshot.debian.org/archive/debian/$SNAPSHOT/ bookworm main" > /tmp/pinned.list
        echo "deb [signed-by=/usr/share/keyrings/debian-archive-keyring.gpg] https://snapshot.debian.org/archive/debian-security/$SNAPSHOT/ bookworm-security main" >> /tmp/pinned.list ;;
    *) echo "Unexpected base image: $ID $VERSION_ID" >&2; exit 1 ;;
esac
apt_opts=(-o Dir::Etc::sourcelist=/tmp/pinned.list -o Dir::Etc::sourceparts=-
          -o Acquire::https::CaInfo=/tmp/ca.crt -o Acquire::Retries=3
          -o Acquire::Check-Valid-Until=false -o APT::Update::Error-Mode=any)
export DEBIAN_FRONTEND=noninteractive
apt-get "${apt_opts[@]}" update -qq
apt-get "${apt_opts[@]}" install -y --no-install-recommends python3 locales tzdata libstdc++6
if [[ "$ID" == debian ]]; then
    apt-get "${apt_opts[@]}" install -y --no-install-recommends ca-certificates zstd
    python3 /install-cli-runtime.py /tmp/ruledsl-cli-runtime
    export RULEDSL_CLI_RUNTIME=/tmp/ruledsl-cli-runtime
    LD_LIBRARY_PATH="$RULEDSL_CLI_RUNTIME" ldd /bundle/bin/ruledslc > /out/cli-libraries.txt
    (cd "$RULEDSL_CLI_RUNTIME" && sha256sum libstdc++.so.6 libgcc_s.so.1) > /out/cli-runtime.sha256
fi
localedef -i en_US -f UTF-8 en_US.UTF-8
localedef -i tr_TR -f UTF-8 tr_TR.UTF-8
dpkg-query -W -f='${binary:Package}\t${Version}\n' | LC_ALL=C sort > /out/packages.tsv
cp /tmp/pinned.list /out/apt-sources.list
python3 /tools/paired/runtime.py /out/runtime.json /bundle/bin/libruledsl_capi.so
python3 /tools/run_host_matrix.py /corpus /bundle /out/matrix

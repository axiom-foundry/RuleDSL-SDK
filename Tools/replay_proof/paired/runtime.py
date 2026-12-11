"""Record the process environment and preserve the exact runtime-library fingerprints."""
import hashlib
import json
import os
import platform
import subprocess
import sys
from pathlib import Path


def with_sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fingerprint():
    fields = {}
    for line in Path('/proc/cpuinfo').read_text().split('\n\n', 1)[0].splitlines():
        key, sep, value = line.partition(':')
        if sep:
            fields[key.strip()] = value.strip()
    run = os.environ['GITHUB_RUN_ID'] + '/' + os.environ['GITHUB_RUN_ATTEMPT']
    boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    return dict(architecture=platform.machine(), model=fields['model name'],
                vendor=fields['vendor_id'], kernel=platform.release(), run=run,
                workflow_commit=os.environ['GITHUB_SHA'], job=os.environ['GITHUB_JOB'],
                boot_fingerprint=hashlib.sha256((run + ':' + boot).encode()).hexdigest())


if __name__ == '__main__':
    result = fingerprint()
    if result['vendor'] not in ('AuthenticAMD', 'GenuineIntel') or result['architecture'] != 'x86_64':
        raise SystemExit(f"Intel or AMD x86_64 required; observed {result['vendor']} {result['model']} {result['architecture']}")
    if len(sys.argv) == 3:
        engine = Path(sys.argv[2])
        release = platform.freedesktop_os_release()
        result.update(os_id=release['ID'], os_version=release['VERSION_ID'],
                      os_display=release['PRETTY_NAME'], python=platform.python_version(),
                      glibc=os.confstr('CS_GNU_LIBC_VERSION'), image=os.environ['BASE_IMAGE'],
                      snapshot=os.environ['SNAPSHOT'], engine_sha256=with_sha(engine))
        linked = subprocess.check_output(['ldd', str(engine)], text=True)
        libs = {}
        for line in linked.splitlines():
            tokens = line.split()
            paths = [Path(t) for t in tokens if t.startswith('/')]
            if paths:
                libs[paths[0].name] = with_sha(paths[0])
        if not {'libstdc++.so.6', 'libc.so.6', 'libgcc_s.so.1'} <= libs.keys():
            raise RuntimeError('Missing expected engine dependency')
        result['libraries'] = libs
    encoded = json.dumps(result, indent=2, sort_keys=True) + '\n'
    Path(sys.argv[1]).write_text(encoded)
    print(encoded)

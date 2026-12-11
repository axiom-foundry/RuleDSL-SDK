"""Repeat the published native Windows cases in three fresh processes."""
import argparse
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from run_host_matrix import RELEASE, capture_cases, digest, write_json

DLL_SHA = RELEASE['libraries']['windows']

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('corpus', type=Path)
    parser.add_argument('bundle', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--sample', action='store_true')
    args = parser.parse_args()
    if sys.platform != 'win32' or platform.machine().lower() not in ('amd64', 'x86_64'):
        raise SystemExit('This replay requires native Windows x86_64')
    dll = args.bundle / 'bin' / 'ruledsl_capi.dll'
    args.out.mkdir(parents=True)
    if args.sample:
        capture_cases(args.corpus, args.bundle, args.out, dll, DLL_SHA)
    else:
        hardware = subprocess.check_output([
            'powershell', '-NoProfile', '-Command',
            'Get-CimInstance Win32_Processor | Select-Object -First 1 Name,Manufacturer | ConvertTo-Json -Compress'
        ], text=True)
        identity = subprocess.check_output([
            'powershell', '-NoProfile', '-Command',
            '(Get-CimInstance Win32_ComputerSystemProduct).UUID; '
            '(Get-CimInstance Win32_OperatingSystem).LastBootUpTime.ToUniversalTime().ToString("o")'
        ], text=True).strip()
        if not identity:
            raise RuntimeError('Missing guest identity')
        write_json(args.out / 'runtime.json', dict(system=platform.system(), os_version=platform.version(),
                   boot_fingerprint=digest(identity.encode()),
                   architecture=platform.machine(), python=platform.python_version(), cpu=json.loads(hardware),
                   engine_sha256=digest(dll.read_bytes()), workflow_commit=os.environ['GITHUB_SHA'],
                   job=os.environ['GITHUB_JOB'], run=os.environ['GITHUB_RUN_ID']+'/'+os.environ['GITHUB_RUN_ATTEMPT']))
        for rep in range(1, 4):
            result = subprocess.run([sys.executable, __file__, str(args.corpus), str(args.bundle),
                                     str(args.out / f'rep-{rep}'), '--sample'], capture_output=True)
            (args.out / f'rep-{rep}.log').write_bytes(result.stdout + result.stderr)
            if result.returncode:
                print((result.stdout + result.stderr).decode(errors='replace'), file=sys.stderr)
                result.check_returncode()

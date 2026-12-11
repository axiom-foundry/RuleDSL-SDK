#!/usr/bin/env python3
"""Run the published RuleDSL v1.1.0 corpus in isolated Linux processes."""
import argparse
import ctypes
import hashlib
import itertools
import json
import locale
import os
import platform
import runpy
import subprocess
import sys
import time
from pathlib import Path

from finance import read, run as run_finance

RELEASE = read('release.json')
COMMIT = RELEASE['sdk']
ENGINE_SHA = RELEASE['libraries']['linux']
LOCALES = {'en_US.UTF-8': '.', 'tr_TR.UTF-8': ','}
ZONES = {'UTC': 0, 'Europe/Istanbul': 10800}
REPETITIONS = 3


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def capture_error(engine, sdk, bytecode, fields, struct_size):
    buffer = (ctypes.c_ubyte * len(bytecode)).from_buffer_copy(bytecode)
    bc = sdk._AXBytecode()
    bc.data = ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte))
    bc.size = len(buffer)
    values, refs = sdk.RuleDSL._build_fields(fields)
    options = sdk._AXEvalOptions()
    options.struct_size = struct_size
    decision = sdk._AXDecision()
    decision.struct_size = ctypes.sizeof(decision)
    error = ctypes.create_string_buffer(2048)
    status = engine._lib.ax_eval_bytecode(engine._compiler, ctypes.byref(bc), values,
                                          len(fields), ctypes.byref(options),
                                          ctypes.byref(decision), error, len(error))
    return status, error.value


def sample(repo, bundle, out):
    out.mkdir()
    effective = locale.setlocale(locale.LC_ALL, '')
    time.tzset()
    decimal = locale.localeconv()['decimal_point']
    offset = time.localtime(1700000000).tm_gmtoff
    if decimal != LOCALES[os.environ['LC_ALL']] or offset != ZONES[os.environ['TZ']]:
        raise RuntimeError('Requested locale or timezone is ineffective')
    write_json(out / 'environment.json', dict(requested_locale=os.environ['LC_ALL'],
               effective_locale=effective, decimal_separator=decimal,
               requested_timezone=os.environ['TZ'], utc_offset_seconds=offset))
    capture_cases(repo, bundle, out, bundle / 'bin/libruledsl_capi.so', ENGINE_SHA)


def capture_cases(repo, bundle, out, engine_path, expected_engine_sha):
    if digest(engine_path.read_bytes()) != expected_engine_sha:
        raise RuntimeError('Unexpected release engine digest')
    sys.path.insert(0, str(bundle / 'bindings/python'))
    import ruledsl
    upstream = runpy.run_path(str(repo / 'Tools/replay_proof/reproduce_cross_machine.py'))
    # The stock producer exercises both paths and emits a strict-compatible decision record.
    sys.argv = ['upstream-reproducer', '--repo', str(repo), '--bundle', str(bundle),
                '--emit-dir', str(out / 'stock')]
    if upstream['main']() != 0:
        raise RuntimeError('Upstream reproducer failed')

    patch_test = runpy.run_path(str(repo / 'Tools/release_bundle/check_patch_103.py'))
    write_json(out / 'patch.json', patch_test['run'](engine_path))

    with ruledsl.RuleDSL(str(engine_path)) as engine:
        if engine.version() != 'RuleDSL/1.1.0 (abi=1)':
            raise RuntimeError('Unexpected native version')
        run_finance(engine, bundle, out, upstream['serialize_decision'])
        for det, fixture in [('DET-001', upstream['DET001_DIR']), ('DET-003', upstream['DET003_DIR'])]:
            folder = repo / fixture
            inputs = folder / 'inputs'
            files = {name: (inputs / name).read_bytes() for name in
                     ['bytecode.axbc', 'canonical_input.json', 'options.json']}
            fields = {f['name']: f['number'] if f['type'] == 'number' else f['text']
                      for f in json.loads(files['canonical_input.json'])['fields']}
            if det == 'DET-001':
                decision = engine.evaluate(files['bytecode.axbc'], fields)
                status = 0
                raw = upstream['serialize_decision'](status, decision)
            else:
                status, raw = capture_error(engine, ruledsl, files['bytecode.axbc'], fields,
                                            json.loads(files['options.json'])['struct_size_override'])
            observed = out / (det + '.bin')
            observed.write_bytes(raw)
            ref = folder / 'outputs' / (det + '_output.bin')
            expected_status = json.loads((folder / 'outputs' / (det + '_smoke.json')).read_text())['run_a']['status_code']
            match = status == expected_status and observed.read_bytes() == ref.read_bytes()
            write_json(out / (det + '.json'), dict(status_code=status,
                       expected_status=expected_status, bytes=len(raw), sha256=digest(raw),
                       expected_sha256=digest(ref.read_bytes()), exact_match=match,
                       corpus_files={k: digest(v) for k, v in files.items()}))
            if not match:
                raise RuntimeError(det + ' differs from the published corpus')


def run(repo, bundle, out):
    out.mkdir(exist_ok=False, parents=True)
    cpu = dict(line.split(':', 1) for line in Path('/proc/cpuinfo').read_text().split('\n\n')[0].splitlines() if ':' in line)
    cpu = {k.strip(): v.strip() for k, v in cpu.items()}
    boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    write_json(out / 'host.json', dict(sdk_commit=COMMIT, boot_fingerprint=digest(boot.encode()), cpu_vendor=cpu['vendor_id'],
               cpu_model=cpu['model name'], architecture=platform.machine(), kernel=platform.release(),
               os=platform.freedesktop_os_release()['PRETTY_NAME'], python=platform.python_version(),
               engine_sha256=digest((bundle / 'bin/libruledsl_capi.so').read_bytes())))
    for loc, zone, rep in itertools.product(LOCALES, ZONES, range(1, REPETITIONS + 1)):
        name = f"{loc.split('.')[0]}_{zone.replace('/', '-')}_{rep}"
        result = subprocess.run([sys.executable, __file__, str(repo), str(bundle), str(out / name), '--sample'],
                                env={**os.environ, 'LC_ALL': loc, 'TZ': zone}, capture_output=True)
        (out / (name + '.log')).write_bytes(result.stdout + result.stderr)
        if result.returncode:
            print((result.stdout + result.stderr).decode(errors='replace')[-1800:], file=sys.stderr)
            result.check_returncode()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('repo', 'bundle', 'out'):
        parser.add_argument(arg, type=Path)
    parser.add_argument('--sample', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    (sample if args.sample else run)(args.repo.resolve(), args.bundle.resolve(), args.out.resolve())

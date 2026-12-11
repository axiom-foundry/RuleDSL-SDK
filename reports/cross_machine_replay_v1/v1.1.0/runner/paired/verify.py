"""Recompute the archived observations against each other and the pinned SDK corpus."""
import argparse
import hashlib
import itertools
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from finance import INPUTS, canonical, read as read_input

RELEASE = read_input('release.json')
SDK = RELEASE['sdk']
LINUX_SHA = RELEASE['libraries']['linux']
WINDOWS_SHA = RELEASE['libraries']['windows']
LOCALES = {'en_US.UTF-8': '.', 'tr_TR.UTF-8': ','}
ZONES = {'UTC': 0, 'Europe/Istanbul': 10800}
CASES = {'DET-001': 'ci-windows', 'DET-003': 'ci-windows-det003'}


def read(path):
    return json.loads(path.read_bytes())


def check(ok, message):
    if not ok:
        raise ValueError(str(message))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def goldens(corpus):
    evidence = corpus / 'reports/determinism_v1_0/2026-07-11/windows-x64'
    result = {}
    for case, folder in CASES.items():
        src = evidence / folder
        result[case] = ( (src/'outputs'/f'{case}_output.bin').read_bytes(),
                         read(src/'outputs'/f'{case}_smoke.json')['run_a']['status_code'],
                         {f: sha((src/'inputs'/f).read_bytes()) for f in ['canonical_input.json','bytecode.axbc','options.json']} )
    return result


def validate_sample(path, log, reference, is_windows):
    record = read(path/'stock/replay_proof.json')
    env = read(path/'stock/environment.json')
    check(record['engine_version_string'] == env['engine_version_string'] == 'RuleDSL/1.1.0 (abi=1)' and record['abi_level'] == 1, path)
    check(env['platform'] == ('windows-x64' if is_windows else 'linux-x64'), path)
    patch = read(path/'patch.json')
    check(patch == {
        'engine': 'RuleDSL/1.1.0 (abi=1)', 'engine_sha256': WINDOWS_SHA if is_windows else LINUX_SHA,
        'bytecode_sha256': 'cfdbaebd5609ccdb85757ab01c2cb20381d3c663d7b4e6435b31d6f2a365bb15',
        'action': 'REVIEW', 'outputs': {'risk_score': 95, 'reported_score': 95},
        'rejected_priorities': ['1.5', '15e-1', '100000000000000001e-17'],
        'integral_priority_action': 'DECLINE', 'compatibility_status': 2}, path/'patch.json')
    raw = {}
    transcript = log.read_text()
    check('RESULT: PASS' in transcript and transcript.count('bytes == committed   : True') == 2, log)
    for case,(gold,status,inputs) in reference.items():
        meta = read(path/f'{case}.json')
        data = (path/f'{case}.bin').read_bytes()
        check(data == gold, f'{path.name}/{case} differs from reference bytes')
        check(meta['exact_match'] is True and meta['status_code'] == meta['expected_status'] == status and
              meta['sha256'] == meta['expected_sha256'] == sha(data) and meta['bytes'] == len(data) and
              meta['corpus_files'] == inputs, path/case)
        raw[case] = data
    for case in ('USD-AT', 'USD-OVER'):
        data = (path / (case + '.bin')).read_bytes()
        check(data == (INPUTS / (case + '.bin')).read_bytes(), (path, case))
        raw[case] = data
    check((path / 'finance.json').read_bytes() == canonical(read_input('expected.json')), path / 'finance.json')
    return raw


def strict(corpus, a, b):
    proc = subprocess.run([sys.executable,str(corpus/'Tools/replay_proof/verify_replay_proof.py'),'--strict',
                           '--a',str(a/'stock/replay_proof.json'),'--b',str(b/'stock/replay_proof.json')],
                          text=True, capture_output=True, check=True)
    match = re.fullmatch(r'PASS: replay proof verified \(proof_hash=([0-9a-f]{64})\)\s*',proc.stdout)
    check(match is not None, 'Strict verifier output')
    return match.group(1)


def verify(corpus, linux, windows=None):
    reference = goldens(corpus)
    locks = read(Path(__file__).with_name('images.json'))
    host = read(linux/'runner.json')
    check(host['vendor'] in ('AuthenticAMD','GenuineIntel') and host['architecture']=='x86_64' and host['job']=='paired-linux', 'x86_64 runner')
    observations = {}
    runtimes = {}
    for distro,version in [('ubuntu','24.04'),('debian','12')]:
        base = linux / distro
        meta = read(base/'runtime.json')
        check(all(meta[k] == v for k,v in host.items()), f'{distro} host continuity')
        check((meta['os_id'],meta['os_version'],meta['image'],meta['snapshot']) ==
              (distro,version,locks[distro],'20261210T000000Z'), f'{distro} userland')
        matrix = base/'matrix'
        native = read(matrix/'host.json')
        check(native['cpu_vendor']==meta['vendor'] and native['architecture']==meta['architecture']
              and native['cpu_model']==meta['model'] and native['kernel']==meta['kernel']
              and native['python']==meta['python'] and native['os']==meta['os_display']
              and native['sdk_commit']==SDK and native['engine_sha256']==meta['engine_sha256']==LINUX_SHA, distro)
        runtimes[distro] = meta
        seen = {}
        for loc,zone,rep in itertools.product(LOCALES,ZONES,range(1,4)):
            key = f"{loc.split('.')[0]}_{zone.replace('/','-')}_{rep}"
            sample = matrix/key
            env = read(sample/'environment.json')
            check(env['effective_locale'].lower().replace('-','')==loc.lower().replace('-','') and
                  env['requested_locale']==loc and env['requested_timezone']==zone and
                  env['decimal_separator']==LOCALES[loc] and env['utc_offset_seconds']==ZONES[zone],sample)
            seen[key] = validate_sample(sample,matrix/(key+'.log'),reference,False)
        check(set(seen)=={p.name for p in matrix.iterdir() if p.is_dir()},distro)
        observations[distro] = seen
    check(runtimes['ubuntu']['glibc'] != runtimes['debian']['glibc'] and
          runtimes['ubuntu']['libraries']['libc.so.6'] != runtimes['debian']['libraries']['libc.so.6'], 'Distinct system libraries')
    pairs = {}
    for key,raw in observations['ubuntu'].items():
        check(raw == observations['debian'][key], f'Distro comparison: {key}')
        pairs[key] = strict(corpus,linux/'ubuntu/matrix'/key,linux/'debian/matrix'/key)
    report = dict(status='PASS',sdk_commit=SDK, workflow_commit=host['workflow_commit'], run=host['run'],
                  linux_processes=24,linux_raw_vs_reference=96,direct_distro_byte_comparisons=len(pairs)*(len(reference)+2),
                  strict_distro_pairs=pairs, golden={k:dict(status=v[1],length=len(v[0]),sha256=sha(v[0])) for k,v in reference.items()})
    if windows is not None:
        win=read(windows/'runtime.json')
        check(win['system']=='Windows' and win['architecture'].lower() in ('amd64','x86_64') and
              win['engine_sha256']==WINDOWS_SHA and win['workflow_commit']==host['workflow_commit'] and
              win['run']==host['run'] and win['job']=='windows-native','Windows provenance')
        check({p.name for p in windows.iterdir() if p.is_dir()}=={f'rep-{n}' for n in range(1,4)},'Windows samples')
        win_pairs={}
        for rep in range(1,4):
            path=windows/f'rep-{rep}'
            raw=validate_sample(path,windows/f'rep-{rep}.log',reference,True)
            key=f'en_US_UTC_{rep}'
            for distro in observations:
                check(raw==observations[distro][key], f'Windows / {distro} raw')
                win_pairs[f'{distro}_{rep}']=strict(corpus,linux/distro/'matrix'/key,path)
        report.update(windows_processes=3,windows_raw_vs_reference=12,windows_linux_direct_byte_comparisons=24,
                      strict_windows_linux_pairs=win_pairs)
    return report


if __name__ == '__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('corpus',type=Path)
    ap.add_argument('linux',type=Path)
    ap.add_argument('--windows',type=Path)
    args=ap.parse_args()
    print(json.dumps(verify(args.corpus,args.linux,args.windows),indent=2,sort_keys=True))

"""Recompute the v1.0.3 release report from extracted observations and the pinned public corpus."""
import argparse
import hashlib
import itertools
import json
import tarfile
import zipfile
from pathlib import Path

from verify import (SDK, LINUX_SHA, WINDOWS_SHA, LOCALES, ZONES, check, goldens,
                    read, strict, validate_sample, verify)


def local_matrix(corpus, folder, platform_name, baseline, reference):
    host = read(folder/'host.json')
    check(host['sdk_commit'] == SDK and host['engine_sha256'] == LINUX_SHA, folder)
    check(host['architecture'] == 'x86_64' and host['cpu_vendor'] == 'GenuineIntel', folder)
    check(platform_name in host['os'], host['os'])
    samples = []
    for loc, zone, rep in itertools.product(LOCALES, ZONES, range(1, 4)):
        label = f"{loc.split('.')[0]}_{zone.replace('/', '-')}_{rep}"
        p = folder/label
        env = read(p/'environment.json')
        check(env['requested_locale'] == loc and env['requested_timezone'] == zone and
              env['effective_locale'].lower().replace('-','') == loc.lower().replace('-','') and
              env['decimal_separator'] == LOCALES[loc] and env['utc_offset_seconds'] == ZONES[zone], p)
        validate_sample(p, folder/(label+'.log'), reference, False)
        strict(corpus, baseline, p)
        samples.append(label)
    check(set(samples) == {p.name for p in folder.iterdir() if p.is_dir()}, folder)
    return host


def check_originals(root, win, receipts):
    records = read(root/'acquisition/github.json')
    check(records['head_sha'] == win['workflow_commit'] and
          str(records['id'])+'/'+str(records['run_attempt']) == win['run'] and
          records['conclusion'] == 'success', 'Actions receipt')
    for item in records['artifacts']:
        name = item['name']
        source = root/'acquisition/actions'/(name+'.zip')
        check('sha256:'+hashlib.sha256(source.read_bytes()).hexdigest() == item['digest'], name)
        directory = (root/'allocations'/name if name.startswith('linux-slot-') else
                     root/'windows' if name.startswith('native-windows-') else root/'comparisons')
        with zipfile.ZipFile(source) as archive:
            members = {m.filename for m in archive.infolist() if not m.is_dir()}
            check(members == {p.relative_to(directory).as_posix() for p in directory.rglob('*') if p.is_file()}, name)
            for member in members:
                check(archive.read(member) == (directory/member).read_bytes(), name+'/'+member)
    for name, item in receipts['hosts'].items():
        source = root/'acquisition'/(name+'.tgz')
        check(hashlib.sha256(source.read_bytes()).hexdigest() == item['archive_sha256'] and
              item['workflow_commit'] == win['workflow_commit'], name+' receipt')
        directory = root/'native'/name
        with tarfile.open(source) as archive:
            members = {m.name: m for m in archive if m.isfile()}
            check(set(members) == {p.relative_to(directory).as_posix() for p in directory.rglob('*') if p.is_file()}, name)
            for member, info in members.items():
                check(archive.extractfile(info).read() == (directory/member).read_bytes(), name+'/'+member)


def main(corpus, root):
    lock = read(root/'acquisition/release.json')
    check(lock['sdk'] == SDK and lock['linux_lib'] == LINUX_SHA and lock['windows_lib'] == WINDOWS_SHA, 'release')
    reference = goldens(corpus)
    machine_rows = []
    windows = root/'windows'
    win = read(windows/'runtime.json')
    baseline = windows/'rep-1'
    sources = read(root/'acquisition/ec2.json')
    check_originals(root, win, sources)
    groups = sorted((root/'allocations').iterdir())
    check(len(groups) == 4 and len({read(p/'runner.json')['boot_fingerprint'] for p in groups}) == 4,
          'four distinct Actions Linux guests')
    for group in groups:
        checked = verify(corpus, group, windows)
        check(checked['status'] == 'PASS', group)
        for distro in ('ubuntu','debian'):
            meta = read(group/distro/'runtime.json')
            for sample in sorted((group/distro/'matrix').iterdir()):
                if sample.is_dir():
                    strict(corpus, baseline, sample)
            machine_rows.append(dict(host=group.name,provider='GitHub Actions',cpu=meta['model'],
                                     os=meta['os_display'],kernel=meta['kernel'],runtime='container',
                                     processes=12,libc=meta['glibc']))
    for p in sorted(windows.glob('rep-*')):
        if p.is_dir():
            strict(corpus, baseline, p)
    machine_rows.append(dict(host='windows',provider='GitHub Actions',cpu=win['cpu']['Name'].strip(),
                             os='Windows Server 2022',kernel=win['os_version'],runtime='native guest',processes=3))
    for name, label, expected_os in [('fedora','Local','Fedora'),('ec2-t3-small','AWS EC2 t3.small','Ubuntu'),
                                     ('ec2-c7i-flex-large','AWS EC2 c7i-flex.large','Ubuntu')]:
        host=local_matrix(corpus,root/'native'/name/'matrix',expected_os,baseline,reference)
        machine_rows.append(dict(host=name,provider=label,cpu=host['cpu_model'],os=host['os'],
                                 kernel=host['kernel'],runtime='native',processes=12))
    check(sources['cleanup']['instance_states']==['terminated','terminated'] and
          sources['cleanup']['remaining_volumes']==0 and sources['cleanup']['group_removed'], 'AWS cleanup')
    total=sum(row['processes'] for row in machine_rows)
    return dict(release='v1.0.3',sdk_source=SDK,engine_source=lock['engine'],workflow_commit=win['workflow_commit'],
                github_run=win['run'],hosts=len({r['host'] for r in machine_rows}),platform_rows=machine_rows,
                fresh_processes=total,golden_output_files=total*len(reference),strict_decision_records=total,
                patch_checks_performed_in_processes=total, result='PASS',
                cases={key:{'status':v[1],'bytes':len(v[0]),'sha256':hashlib.sha256(v[0]).hexdigest()}
                       for key,v in reference.items()})


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('corpus',type=Path)
    p.add_argument('observations',type=Path)
    args=p.parse_args()
    print(json.dumps(main(args.corpus,args.observations),indent=2,sort_keys=True))

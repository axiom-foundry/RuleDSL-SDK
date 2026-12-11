"""Verify the v1.1.0 qualification archives offline (Python 3.12 or newer)."""
import argparse
import hashlib
import importlib.util
import itertools
import json
from pathlib import Path, PurePosixPath
import re
import tarfile
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[2]
spec = importlib.util.spec_from_file_location("paired_checks", ROOT / "runner/paired/verify.py")
paired = importlib.util.module_from_spec(spec)
spec.loader.exec_module(paired)
from finance import canonical, read as fixture

read = paired.read
check = paired.check
sha = paired.sha
RUN = 48863419365
CAPTURE = "6eb1b20129c3f1f5de4a42ad24fc2101e385c07d"
FIRST_CAPTURE = "84dfdacd08b247d8d74f0b763652a2e185225b81"
CLI_LIBS = {"libstdc++.so.6": "6ccb69e2ae497c736f36d250b12975bf4af688c3230a10102c74904b386ba816",
            "libgcc_s.so.1": "0a4d77ac1fa2c3556417ab791b4648898bee93f86d3f0d1beb3ccf70d4f14d09"}
NATIVE = {"ec2-c7i-flex-large": "c7i-flex.large", "ec2-t3-small": "t3.small", "fedora-matrix": "workstation"}
LEGACY_PROOF = "https://github.com/axiom-foundry/RuleDSL-SDK/actions/runs/48862544889"


def unpack(archive, dest, digest, size):
    data = archive.read_bytes()
    check(len(data) == size and sha(data) == digest, archive.name + " checksum")
    dest.mkdir()
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as source:
            for name in source.namelist():
                path = PurePosixPath(name)
                check(not path.is_absolute() and ".." not in path.parts and "\\" not in name and ":" not in name, name)
            source.extractall(dest)
    else:
        with tarfile.open(archive) as source:
            check(all(item.isfile() or item.isdir() for item in source), archive.name)
            source.extractall(dest, filter="data")


def linux_samples(matrix):
    samples = []
    for locale, timezone, repeat in itertools.product(paired.LOCALES, paired.ZONES, (1, 2, 3)):
        key = f"{locale.split('.')[0]}_{timezone.replace('/', '-')}_{repeat}"
        path = matrix / key
        env = read(path / "environment.json")
        check(env["requested_locale"] == locale and env["requested_timezone"] == timezone and
              env["effective_locale"].lower().replace("-", "") == locale.lower().replace("-", "") and
              env["decimal_separator"] == paired.LOCALES[locale] and env["utc_offset_seconds"] == paired.ZONES[timezone], path)
        samples.append(path)
    check({p.name for p in samples} == {p.name for p in matrix.iterdir() if p.is_dir()}, matrix)
    return samples


def linux_identity(meta):
    check(meta["cpu_vendor"] in ("AuthenticAMD", "GenuineIntel") and meta["cpu_model"].strip() and
          meta["architecture"] == "x86_64" and meta["engine_sha256"] == paired.LINUX_SHA and
          meta["sdk_commit"] == paired.SDK, meta)
    return {"boot_fingerprint": meta["boot_fingerprint"], "cpu": meta["cpu_model"].strip(), "vendor": meta["cpu_vendor"]}


def capture_jobs(github):
    check((github["id"], github["head_sha"], github["conclusion"], github["run_attempt"]) ==
          (RUN, CAPTURE, "success", 1), "GitHub acquisition")
    jobs = {}
    for j in github["jobs"]:
        win = re.fullmatch(r"windows-native \(([1-8])\)", j["name"])
        lin = re.fullmatch(r"paired-linux \(([1-4]), (ubuntu-(?:22|24)\.04)\)", j["name"])
        check(bool(win or lin) and j["conclusion"] == "success", j)
        name = f"windows-slot-1-{win[1]}" if win else f"linux-slot-1-{lin[1]}"
        check(j["labels"] == (["windows-2022"] if win else [lin[2]]) and name not in jobs, j)
        jobs[name] = j
    names = {f"{os_}-slot-1-{i}" for os_, n in [("windows", 8), ("linux", 4)] for i in range(1, n + 1)}
    check(set(jobs) == names and sorted(a["name"] for a in github["artifacts"]) == sorted(names), "Full GitHub roster")
    return jobs


def derive(directory, root=ROOT):
    provenance = read(root / "provenance.json")
    gh = provenance["github"]
    jobs = capture_jobs(gh)
    observed = {}
    names = set()
    native_records = {}
    reference = paired.goldens(REPO)
    expected = fixture("expected.json")
    business = fixture("business.json")
    check(len(business["policies"]) == len(expected["bytecode_sha256"]) == 23 and
          len(expected["business"]) == len(business["cases"]) == len(set(map(canonical, business["cases"]))) == 85 and
          [x["action"] for x in expected["business"]] == [x["expected_action"] for x in business["cases"]],
          "Business scenario count and expected actions")
    check([(x["fields"], x["action"]) for x in expected["usd"]] == [
        ({"currency": "USD", "amount_cents": amount}, action) for amount, action in
        ((999999999, "ALLOW"), (1000000000, "ALLOW"), (1000000001, "REVIEW"), (1000000002, "REVIEW"))], "USD cases")
    raw_ref = {k: v[0] for k, v in reference.items()}
    raw_ref.update({k: (ROOT / "runner/inputs" / (k + ".bin")).read_bytes() for k in ("USD-AT", "USD-OVER")})
    proof_reference = None
    strict_hash = None

    def add(label, identity, systems, receipt_path, windows=False):
        nonlocal proof_reference, strict_hash
        check(label not in observed and re.fullmatch("[0-9a-f]{64}", identity["boot_fingerprint"]), label)
        check(identity["boot_fingerprint"] not in {r["boot_fingerprint"] for r in observed.values()}, "Duplicate guest " + label)
        env_counts = {}
        for display, samples in systems:
            env_counts[display] = len(samples)
            for path in samples:
                raw = paired.validate_sample(path, path.with_suffix(".log"), reference, windows)
                check(raw == raw_ref, path)
                if proof_reference is None:
                    proof_reference = path
                    strict_hash = paired.strict(REPO, path, path)
                check(paired.strict(REPO, proof_reference, path) == strict_hash, path)
                if windows:
                    e = read(path / "stock/environment.json")
                    check((e["os_release"], e["os_version"]) == ("2022Server", "10.0.20348"), e)
                if (label, path.name) in (("windows-slot-1-1", "rep-1"), ("ec2-c7i-flex-large", "en_US_UTC_1")):
                    native_records["windows" if windows else "linux"] = {
                        "archive": receipt_path.name, "sample": str(path.relative_to(directory / label)).replace("\\", "/"),
                        "os": display, "cpu": identity["cpu"], "engine_sha256": paired.WINDOWS_SHA if windows else paired.LINUX_SHA,
                        "observed": read(path / "finance.json")}
        observed[label] = dict(identity, processes_by_environment=env_counts)

    def extract(name, digest, size, label):
        check(name == label + (".zip" if label in jobs else ".tgz"), name)
        archive = root / "captures" / name
        unpack(archive, directory / label, digest, size)
        names.add(name)
        return archive

    for a in gh["artifacts"]:
        label = a["name"]
        check(re.fullmatch("sha256:[0-9a-f]{64}", a["digest"]), label)
        archive = extract(a["file"], a["digest"][7:], a["size_in_bytes"], label)
        dest = directory / label
        windows = label.startswith("windows")
        host = read(dest / ("runtime.json" if windows else "runner.json"))
        check(host["run"] == f"{RUN}/1" and host["workflow_commit"] == CAPTURE and
              host["job"] == ("windows-native" if windows else "paired-linux"), label)
        if windows:
            check(host["architecture"].lower() == "amd64" and host["system"] == "Windows" and
                  host["engine_sha256"] == paired.WINDOWS_SHA and host["cpu"]["Manufacturer"] in ("AuthenticAMD", "GenuineIntel"), host)
            samples = [dest / f"rep-{i}" for i in range(1, 4)]
            check(set(samples) == {p for p in dest.iterdir() if p.is_dir()}, label)
            identity = {"cpu": host["cpu"]["Name"].strip(), "vendor": host["cpu"]["Manufacturer"],
                        "boot_fingerprint": host["boot_fingerprint"]}
            systems = [("Windows Server 2022", samples)]
        else:
            pair = paired.verify(REPO, dest)
            check(pair["direct_distro_byte_comparisons"] == 48, label)
            systems = []
            for distro in ("ubuntu", "debian"):
                meta = read(dest / distro / "matrix/host.json")
                identity = linux_identity(meta)
                check(host["boot_fingerprint"] == identity["boot_fingerprint"], label)
                systems.append((meta["os"] + " (container)", linux_samples(dest / distro / "matrix")))
            libs = dict(line.split()[::-1] for line in (dest / "debian/cli-runtime.sha256").read_text().splitlines())
            links = (dest / "debian/cli-libraries.txt").read_text()
            check(libs == CLI_LIBS and all(f"=> /tmp/ruledsl-cli-runtime/{lib} " in links for lib in libs), label)
        add(label, identity, systems, archive, windows)

    ec2 = provenance["ec2"]
    check(set(ec2["hosts"]) == set(NATIVE) - {"fedora-matrix"} and
          ec2["cleanup"] == {"instance_states": ["terminated", "terminated"], "remaining_volumes": 0,
                             "group_removed": True, "transfer_bucket_removed": True}, "EC2 receipt")
    for label, kind in NATIVE.items():
        local = label == "fedora-matrix"
        info = provenance["workstation"] if local else ec2["hosts"][label]
        check(info["workflow_commit"] == FIRST_CAPTURE and (local or
              (info["instance_type"], info["region"]) == (kind, "eu-north-1")), label)
        archive = extract(label + ".tgz", info["archive_sha256"], info["bytes"], label)
        matrix = directory / label / "matrix"
        meta = read(matrix / "host.json")
        check(meta["os"].startswith("Fedora Linux 45" if local else "Ubuntu 24.04.5 LTS"), label)
        add(label, linux_identity(meta), [(meta["os"], linux_samples(matrix))], archive)

    check(names == {p.name for p in (root / "captures").iterdir()} and provenance["initial_attempt"] == LEGACY_PROOF, "Archive inventory")
    check(set(native_records) == {"linux", "windows"}, "Native finance records")
    counts = [n for h in observed.values() for n in h["processes_by_environment"].values()]
    summary = {"status": "PASS", "sdk_commit": paired.SDK, "engine_commit": fixture("release.json")["engine"],
               "native_x86_64_hosts": len(observed), "host_userland_combinations": len(counts), "fresh_processes": sum(counts),
               "reference_files_matched": sum(counts) * len(raw_ref), "unique_business_cases": len(business["cases"]),
               "business_policy_sources": len(business["policies"]), "strict_det001_proof_hash": strict_hash,
               "finance_record_sha256": sha(canonical(expected)), "hosts": observed, "reference_outputs": {
                   key: {"bytes": len(data), "sha256": sha(data), "status_code": reference[key][1] if key in reference else 0}
                   for key, data in raw_ref.items()}}
    return {"summary.json": summary, **{f"records/{k}.json": v for k, v in native_records.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-derived", action="store_true", help="write the summary and readable native records")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        derived = derive(Path(tmp))
    for name, data in derived.items():
        path = ROOT / name
        if args.write_derived:
            path.parent.mkdir(exist_ok=True)
            path.write_bytes((json.dumps(data, indent=2, sort_keys=True) + "\n").encode())
        else:
            check(read(path) == data, f"{name} differs from archived observations")
    s = derived["summary.json"]
    print(f"PASS: {s['reference_files_matched']} reference files, {s['fresh_processes']} fresh processes, "
          f"{s['native_x86_64_hosts']} x86_64 hosts, {s['unique_business_cases']} business cases per process")


if __name__ == "__main__":
    main()

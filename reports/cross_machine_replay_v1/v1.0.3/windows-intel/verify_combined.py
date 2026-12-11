"""Rebuild the combined v1.0.3 result from the two published captures (Python 3.12+)."""
import hashlib
import json
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE_ARCHIVE_SHA = "9607c06266645aa36fc9df74510a8b32b0c5eaa71a45c8763d01090d20010ace"
WORKFLOW_SHA = "1317a1ad46b9dbdf270832dea8566e06a5ccc0bd"
RUN = "48847844427/1"


def require(condition, label):
    if not condition:
        raise ValueError(label)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_combined(work):
    baseline_dir = HERE.parent
    archive_path = baseline_dir / "observations.tar.gz"
    require(sha(archive_path) == BASE_ARCHIVE_SHA, "Original release archive digest")
    with tarfile.open(archive_path) as tar:
        tar.extractall(work, filter="data")
    baseline = work / "observations"
    corpus = baseline / "corpus"
    harness = baseline / "harness/Tools/replay_proof/paired"
    sys.path.insert(0, str(harness))
    from verify import WINDOWS_SHA, goldens, strict, validate_sample

    recorded = (baseline_dir / "summary.json").read_bytes()
    rebuilt = subprocess.check_output([sys.executable, str(harness / "verify_hosts.py"),
                                       str(corpus), str(baseline)])
    require(rebuilt == recorded, "Original release summary")
    base = json.loads(rebuilt)
    golden = goldens(corpus)
    receipt = json.loads((HERE / "github-run.json").read_bytes())
    require(receipt["head_sha"] == WORKFLOW_SHA and receipt["conclusion"] == "success"
            and f"{receipt['id']}/{receipt['run_attempt']}" == RUN, "GitHub run")
    jobs = receipt["jobs"]
    require(len(jobs) == 4 and {job["name"] for job in jobs}
            == {f"windows-probe ({n})" for n in range(1, 5)}
            and all(job["labels"] == ["windows-2022"] and job["conclusion"] == "success"
                    for job in jobs), "Four completed Windows jobs")
    inventory = {item["name"]: item for item in receipt["artifacts"]}
    require(len(receipt["artifacts"]) == 4 and set(inventory)
            == {f"windows-probe-{n}-1" for n in range(1, 5)}, "Four probe artifacts")
    require({p.name for p in (HERE / "artifacts").glob("*.zip")}
            == {name + ".zip" for name in inventory}, "Downloaded ZIP inventory")
    matched_hosts = []
    probes = []
    for slot in range(1, 5):
        name = f"windows-probe-{slot}-1"
        path = HERE / "artifacts" / (name + ".zip")
        require("sha256:" + sha(path) == inventory[name]["digest"]
                and path.stat().st_size == inventory[name]["size_in_bytes"], name)
        with zipfile.ZipFile(path) as original:
            names = original.namelist()
            probe = json.loads(original.read("probe.json"))
            require(probe["slot"] == slot and probe["run"] == RUN and probe["workflow_commit"] == WORKFLOW_SHA
                    and probe["architecture"].lower() == "amd64"
                    and probe["os"] == "Microsoft Windows Server 2022 Datacenter"
                    and probe["build"] == "20348", name + " platform")
            eligible = probe["manufacturer"] == "GenuineIntel" and "xeon" in probe["cpu"].lower()
            require(eligible == probe["eligible"], name + " eligibility")
            probes.append({"slot": slot, "cpu": probe["cpu"], "replayed": eligible})
            if not eligible:
                require(names == ["probe.json"], name + " inventory")
                continue
            expected = {"probe.json", "samples/runtime.json"}
            for n in range(1, 4):
                expected.add(f"samples/rep-{n}.log")
                expected.update(f"samples/rep-{n}/{file}" for file in (
                    "DET-001.bin", "DET-001.json", "DET-003.bin", "DET-003.json",
                    "patch.json", "stock/environment.json", "stock/replay_proof.json"))
            require(len(names) == len(expected) and set(names) == expected, name + " samples")
            destination = work / name
            original.extractall(destination)
        samples = destination / "samples"
        runtime = json.loads((samples / "runtime.json").read_bytes())
        require(runtime["system"] == "Windows" and runtime["architecture"].lower() == "amd64"
                and runtime["os_version"] == "10.0." + probe["build"]
                and runtime["cpu"]["Manufacturer"] == probe["manufacturer"]
                and runtime["cpu"]["Name"].strip() == probe["cpu"] and runtime["run"] == RUN
                and runtime["job"] == "windows-probe" and runtime["workflow_commit"] == WORKFLOW_SHA
                and runtime["engine_sha256"] == WINDOWS_SHA, name + " runtime")
        for n in range(1, 4):
            sample = samples / f"rep-{n}"
            validate_sample(sample, samples / f"rep-{n}.log", golden, True)
            strict(corpus, baseline / "windows/rep-1", sample)
        matched_hosts.append({"slot": slot, "cpu": probe["cpu"], "os": probe["os"],
                              "build": probe["build"], "processes": 3, "outputs": 3 * len(golden)})
    require(matched_hosts, "Intel Xeon sample required")
    added = sum(h["processes"] for h in matched_hosts)
    return {
        "release": base["release"], "sdk_commit": base["sdk_source"], "result": "PASS",
        "case_count": len(golden), "cases": base["cases"],
        "baseline_hosts": base["hosts"], "baseline_processes": base["fresh_processes"],
        "baseline_outputs": base["golden_output_files"], "probe_run": RUN,
        "probes": probes, "added_hosts": matched_hosts,
        "total_hosts": base["hosts"] + len(matched_hosts),
        "total_processes": base["fresh_processes"] + added,
        "total_outputs": base["golden_output_files"] + added * len(golden),
        "strict_decision_records": base["strict_decision_records"] + added,
    }


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(verify_combined(Path(tmp)), indent=2, sort_keys=True))

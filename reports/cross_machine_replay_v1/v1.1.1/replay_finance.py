"""Run the recorded finance cases with an unpacked official v1.1.1 bundle."""
import argparse
import os
from pathlib import Path
import runpy
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "runner"))
from finance import check, read, run, sha


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path, help="extracted bundle directory containing bin and bindings")
    parser.add_argument("output", type=Path, help="new directory for finance.json and the two USD records")
    args = parser.parse_args()
    bundle = args.bundle.resolve()
    win = os.name == "nt"
    library = bundle / "bin" / ("ruledsl_capi.dll" if win else "libruledsl_capi.so")
    check(sha(library.read_bytes()) == read("release.json")["libraries"]["windows" if win else "linux"], "Unexpected native library")
    sys.path.insert(0, str(bundle / "bindings/python"))
    import ruledsl
    check(Path(ruledsl.__file__).resolve() == bundle / "bindings/python/ruledsl.py", "Unexpected binding")
    serialize = runpy.run_path(str(HERE.parents[2] / "Tools/replay_proof/reproduce_cross_machine.py"))["serialize_decision"]
    out = args.output.resolve()
    if out.exists():
        parser.error("Choose a new output directory.")
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp) / "result"
        stage.mkdir()
        with ruledsl.RuleDSL(str(library)) as engine:
            check(engine.version() == "RuleDSL/1.1.1 (abi=1)", "Unexpected engine version")
            run(engine, bundle, stage, serialize)
        stage.rename(out)
    print("85/85 business scenarios matched.")
    print("USD 10,000,000.00  ALLOW")
    print("USD 10,000,000.01  REVIEW")
    print("Full receipt:", out / "finance.json")


if __name__ == "__main__":
    main()

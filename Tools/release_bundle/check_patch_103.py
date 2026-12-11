"""Exercise the v1.0.3 corrections through a customer's Python binding and native library."""
import argparse
import ctypes
import hashlib
import json
from pathlib import Path

import ruledsl


def check(condition, label):
    if not condition:
        raise ValueError(label)


def run(library):
    policy = ("rule recalc { when amount > 100; then risk_score = 95, "
              "reported_score = risk_score, review; }")
    ranking = ("rule first priority 1 { when true; then allow; } "
               "rule second priority %s { when true; then decline; }")
    with ruledsl.RuleDSL(str(library)) as engine:
        bytecode = engine.compile(policy)
        check(engine.check_compatibility(bytecode)["compatible"], "AXBC compatibility")
        decision = engine.evaluate(bytecode, {"amount": 200, "risk_score": 10})
        check(decision.rule_name == "recalc" and decision.action == "REVIEW", "risk review")
        check(decision.outputs == {"reported_score": 95, "risk_score": 95}, "assigned fields")
        check(not engine.evaluate(bytecode, {"amount": 20, "risk_score": 10}).outputs,
              "outputs from an untaken rule")

        invalid = []
        for token in ("1.5", "15e-1", "100000000000000001e-17"):
            try:
                engine.compile(ranking % token)
            except ruledsl.CompileError as error:
                check("Priority must be an integer" in str(error), "priority diagnostic")
                invalid.append(token)
            else:
                raise ValueError("fractional priority accepted: " + token)
        ranked = engine.evaluate(engine.compile(ranking % "20e-1"), {})
        check(ranked.rule_name == "second" and ranked.action == "DECLINE", "integral priority")

        info = ruledsl._AXCompatibilityInfo()
        info.struct_size = ctypes.sizeof(ctypes.c_uint32)
        before = bytes(info)
        buffer = (ctypes.c_ubyte * len(bytecode)).from_buffer_copy(bytecode.data)
        status = engine._lib.ax_check_bytecode_compatibility(buffer, len(buffer), ctypes.byref(info))
        check(status == 2 and bytes(info) == before, "compatibility record size contract")

        return {"engine": engine.version(), "engine_sha256": hashlib.sha256(library.read_bytes()).hexdigest(),
                "bytecode_sha256": hashlib.sha256(bytecode.data).hexdigest(), "action": decision.action,
                "outputs": decision.outputs, "rejected_priorities": invalid, "integral_priority_action": ranked.action,
                "compatibility_status": status}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.library.resolve()), indent=2, sort_keys=True))

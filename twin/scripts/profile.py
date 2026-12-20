#!/usr/bin/env python3
"""Convert local RUA compilation and gripper receipt files to a six-axis twin profile."""

import argparse
import json
import math
from pathlib import Path
import re
import sys

JOINTS = ["shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper"]


def number(x):
    if type(x) not in (int, float) or not math.isfinite(x):
        raise ValueError("Expected a finite number.")
    return x


def pair(receipt, arm):
    if receipt["phase"]["state"] != "completed" or receipt["arms"] != [arm]:
        raise ValueError("Use completed single-arm receipts for the same arm.")
    if len(receipt["requested_steps"]) != 1 or len(receipt["steps"]) != 1:
        raise ValueError("Expected one step in each gripper receipt.")
    requests = receipt["requested_steps"][0]["arms"]
    replies = receipt["steps"][0]
    if list(requests) != [arm] or len(replies) != 1 or replies[0]["arm"] != arm:
        raise ValueError("A requested arm and its receipt must match the compilation.")
    request = requests[arm]
    command = replies[0]["record"]["command"]
    if request["kind"] != "gripper" or command["kind"] != "gripper":
        raise ValueError("Expected standalone gripper actions in native units.")
    opening = number(request["gripper_opening"])
    if not 0 <= opening <= 1:
        raise ValueError("Expected opening fractions between zero and one.")
    return opening, number(command["target_angle_radians"])


def endpoints(pairs):
    if len({u for u, _ in pairs}) < 3:
        raise ValueError("Supply at least three distinct openings to fit and check the jaw mapping.")
    u0, angle0 = pairs[0]
    u1, angle1 = next(p for p in pairs[1:] if p[0] != u0)
    span = (angle1 - angle0) / (u1 - u0)
    closed = angle0 - u0 * span
    if not 0 < abs(span) < math.tau:
        raise ValueError("Expected the jaw travel in radians within one turn.")
    if any(abs(closed + span * u - angle) > 1e-9 for u, angle in pairs):
        raise ValueError("Inconsistent jaw mapping. Check units, setup and full-precision receipts.")
    return [closed, closed + span]


def convert(compilation, receipts, table=None):
    """Allowlist numeric fields and fixed labels. Never return raw IDs or commands."""
    targets = compilation["targets"]
    if len(targets) != 1:
        raise ValueError("Supply one compiled SO-101 target.")
    arm, target = next(iter(targets.items()))
    if (target["control_mode"] != "planned_ik" or target["has_gripper"] is not True
            or target["joint_count"] != 5 or len(target["joint_limits"]) != 5):
        raise ValueError("Expected a planned SO-101 with five joints and a gripper.")
    limits = []
    for lo, hi in target["joint_limits"]:
        if not 0 < number(hi) - number(lo) < math.tau:
            raise ValueError("Expected increasing joint limits in radians within one turn.")
        limits.append([lo, hi])
    limits.append(endpoints([pair(r, arm) for r in receipts]))
    if table is not None and (type(table) is not int or not 1 <= table <= 9999):
        raise ValueError("Expected a positive table number below 10000.")
    version = compilation.get("compiler_version", "")
    name = "RUA"
    if isinstance(version, str) and re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,3}){2}", version):
        name += " " + version
    count = {3: "three", 4: "four"}.get(len(receipts), str(len(receipts)))
    return dict(names=JOINTS.copy(), limits_rad=limits, label=f"Table {table}" if table else "SO-101",
                source=f"{name} · compile metadata + {count} historical gripper targets")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compilation", type=Path, help="Native compile-only artifact")
    parser.add_argument("receipts", nargs="+", type=Path,
                        help="Raw single-step gripper job records with at least three distinct openings")
    parser.add_argument("--table", type=int, help="Optional numeric table label")
    args = parser.parse_args()
    try:
        files = [args.compilation, *args.receipts]
        compiled, *records = [json.loads(path.read_text(encoding="utf-8")) for path in files]
        result = convert(compiled, records, args.table)
    except (OSError, UnicodeError, KeyError, TypeError, AttributeError, IndexError,
            OverflowError, json.JSONDecodeError):
        parser.exit(1, "Expected readable RUA compile and raw job inspection files.\n")
    except ValueError as exc:
        parser.exit(1, f"{exc}\n")
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    print()


if __name__ == "__main__":
    main()

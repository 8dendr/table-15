"""Write a local station worksheet or validate it offline. Never enables a robot."""

import argparse
import json
from pathlib import Path

from .planner import Pause, validate_layout


def template():
    docs = Path(__file__).resolve().parents[1] / "docs"
    return {
        "calibrated": False,
        "setup": "",
        "layout": {"blue": [None] * 3, "red": [None] * 3, "black": [None] * 3},
        "buffer": [None] * 3,
        "output": [None] * 3,
        "tolerance_mm": 5,
        "tolerance_deg": 6,
        "clearance_size_mm": [None] * 2,
        "motion": {
            "inspection": [None] * 4,
            "pick_z": None,
            "vertical_step_mm": 10,
            "pen_grip": None,
            "open": None,
            "jaw_offset_deg": None,
            "zones": {key: [None] * 4 for key in ("tray", "buffer", "output", "supply")},
        },
        "box": {
            "id": "",
            "tolerance_mm": 4,
            "base": [None] * 2,
            "park": [None] * 2,
            "inside_mm": [None] * 4,
            "operator_lift_check": False,
            "primitives": [
                {
                    "name": "vertical-lift",
                    "handle": [None] * 2,
                    "grasp": [None] * 3,
                    "release": [None] * 3,
                    "lift_z": None,
                    "yaw_deg": None,
                    "grip": None,
                }
            ],
        },
        **json.loads((docs / "rua.example.json").read_text()),
        "vision": json.loads((docs / "vision.example.json").read_text()),
    }


def validate(cfg):
    from .station import Station

    if cfg.get("calibrated") is not True:
        raise Pause(
            "Complete the station checklist including measurements before enabling calibration."
        )
    validate_layout(cfg["layout"], cfg)
    station = Station(cfg)
    station.validate()
    return station


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", type=Path)
    args = parser.parse_args()
    if args.check:
        try:
            validate(json.loads(args.check.read_text()))
        except (Pause, KeyError, TypeError, ValueError, IndexError) as exc:
            parser.error(f"Check the station worksheet. {exc}")
        print(
            "Offline geometry checks passed. Reach, paths and calibration still need operator verification."
        )
    else:
        dest = Path("local/station.json")
        dest.parent.mkdir(exist_ok=True)
        with dest.open("x") as f:
            json.dump(template(), f, indent=2)
        print("Edit local/station.json. Replace synthetic camera data. Never commit this file.")

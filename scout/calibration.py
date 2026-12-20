"""Distinguish a rehearsal, a camera survey and an operator-measured station."""

import json
from pathlib import Path
from uuid import UUID

from .planner import Pause

EXAMPLE_ROBOT = str(UUID(int=0))
EXAMPLE_CAMERA = "example_overhead"


def template():
    """Assemble one fresh, disabled worksheet. Never read local files or credentials."""
    docs = Path(__file__).resolve().parents[1] / "docs"

    def read(name):
        return json.loads((docs / f"{name}.example.json").read_text())

    return {**read("fixture"), **read("rua"), "vision": read("vision")}


def require_measured(cfg):
    # Older operator worksheets predate calibration_source. Keep their existing checks.
    if (
        cfg.get("calibration_source", "measured") != "measured"
        or cfg.get("setup") == "example-table-15"
        or cfg["rua"].get("robot_id") == EXAMPLE_ROBOT
        or EXAMPLE_CAMERA in cfg["rua"].get("required_cameras", [])
        or cfg["vision"].get("camera") == EXAMPLE_CAMERA
        or (cfg.get("box") or {}).get("id") == "example-lift-off"
    ):
        raise Pause("Example or survey only. Measure the station before using a robot.")
    if cfg.get("calibrated") is not True or not cfg["setup"].strip():
        raise Pause("Complete the station checklist and operator verification first.")
    if "calibration_source" in cfg:
        pending = unchanged_groups(cfg)
        if pending:
            raise Pause("Still identical to the synthetic example: " + ", ".join(pending))


def unchanged_groups(cfg):
    """Compare whole measurement groups without disclosing local values."""
    example = template()
    groups = {
        "overhead registration": ("vision.markers",),
        "pickup and inspection": ("motion.inspection", "motion.pick_z", "motion.pen_grip"),
        "tray and transfer points": ("layout", "buffer", "output"),
        "workspace and zones": ("rua.bounds_mm", "motion.zones"),
        "lid motion": ("box.primitives",),
        "side camera landmarks": (
            "vision.box.lift.base_px",
            "vision.box.lift.seated_px",
            "vision.box.lift.raised_px",
        ),
    }

    def value(data, path):
        for key in path.split("."):
            if not isinstance(data, dict):
                return None
            data = data.get(key)
        return data

    return [
        label
        for label, paths in groups.items()
        if all(value(cfg, p) == value(example, p) for p in paths)
    ]

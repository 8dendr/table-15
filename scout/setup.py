"""Write a private worksheet, review it, or rehearse offline. Never enable a robot."""

import argparse
import json
from pathlib import Path

from .calibration import require_measured, template, unchanged_groups
from .errors import StationError
from .planner import Pause


def validate(cfg):
    require_measured(cfg)
    from .station import Station

    station = Station(cfg)
    station.validate_geometry()
    return station


def example():
    from .rehearsal import rehearse
    from .station import Station

    cfg = template()
    if cfg["calibrated"] is not False or cfg["calibration_source"] != "synthetic":
        raise Pause("Expected a disabled synthetic example.")
    print("SYNTHETIC · Offline only. No devices, private station or network.")
    station = Station(cfg)
    station.validate_geometry()
    station.pen_zone([324, 2, 0])
    print("Geometry checked for the tray, buffer, output, supply, box and lid park.")
    for line in rehearse(cfg):
        print(line)
    print("Replay complete. Physical calibration and reach remain unverified.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--example", action="store_true", help="replay synthetic overhead frames")
    mode.add_argument("--review", type=Path, help="list groups still identical to the example")
    mode.add_argument("--check", type=Path, help="validate a measured worksheet offline")
    args = parser.parse_args()
    try:
        if args.example:
            example()
        elif args.review:
            pending = unchanged_groups(json.loads(args.review.read_text()))
            print("Groups identical to the synthetic example:")
            for name in pending:
                print(f"  - {name}")
            print("Review every field with the operator. Differences do not prove calibration.")
        elif args.check:
            validate(json.loads(args.check.read_text()))
            print("Geometry checks passed. Reach and paths still need operator verification.")
        else:
            dest = Path("local/station.json")
            dest.parent.mkdir(exist_ok=True)
            with dest.open("x") as f:
                json.dump(template(), f, indent=2)
                f.write("\n")
            print("Created local/station.json with synthetic values. See docs/calibration.md.")
    except FileExistsError:
        parser.error("Existing station preserved. Use --review local/station.json.")
    except ImportError as exc:
        parser.error(f"Install requirements-vision.txt in the active environment. {exc}")
    except (Pause, StationError, KeyError, TypeError, ValueError, IndexError, OSError) as exc:
        parser.error(f"Check the station worksheet. {exc}")


if __name__ == "__main__":
    main()

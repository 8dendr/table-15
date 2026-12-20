"""Supervised lift-and-place routines for a measured, unobstructed fixture."""

import asyncio
import math

from .calibration import require_measured
from .planner import Pause, axes, validate_layout
from .rua import Rua
from .vision import Vision


def check(test, message):
    if not test:
        raise Pause(message)


def inside(xy, rect):
    return rect[0] <= xy[0] <= rect[2] and rect[1] <= xy[1] <= rect[3]


def contains(rect, pose, size):
    # Require the entire padded pen footprint to be inside a taught zone.
    a, b = axes(pose)
    return all(
        inside([pose[i] + a[i] * s * size[0] / 2 + b[i] * t * size[1] / 2 for i in (0, 1)], rect)
        for s in (-1, 1)
        for t in (-1, 1)
    )


def separated(a, b):
    return a[0] > b[2] or a[1] > b[3] or a[2] < b[0] or a[3] < b[1]


class Station:
    real = True

    def __init__(self, config):
        self.cfg = config
        self.motion = config["motion"]
        self.rua = Rua(config["rua"])
        self.vision = Vision(config["vision"], self.rua.snapshot)
        self.lift_check = None
        self.box_state = None
        self.registry = {}
        self.share_images = False

    async def start(self):
        self.validate()
        await self.rua.start()
        await self.rua.check()

    def validate_reference(self, layout):
        tray = self.motion["zones"]["tray"]
        for pose in layout.values():
            check(contains(tray, pose, self.cfg["clearance_size_mm"]), "Slot outside tray.")
        check(set(layout) == set(self.cfg["vision"]["colors"]), "Layout and camera colours differ.")

    def validate(self):
        require_measured(self.cfg)
        self.validate_geometry()

    def validate_geometry(self):
        """Static checks shared by the offline example and the measured station."""
        cfg, m = self.cfg, self.motion
        validate_layout(cfg["layout"], cfg)
        check(
            0 < cfg["tolerance_mm"] <= 10 and 0 < cfg["tolerance_deg"] <= 12,
            "Use tight placement tolerances.",
        )
        size = cfg["clearance_size_mm"]
        check(
            size[0] >= cfg["vision"]["length_mm"][1] and size[1] >= cfg["vision"]["width_mm"][1],
            "Pad the full pen footprint for jaw clearance.",
        )
        check(
            0 < m["pen_grip"] < m["open"] <= 1 and 1 <= m["vertical_step_mm"] <= 15,
            "Check pen opening and vertical increment.",
        )
        check(
            m["pick_z"] < m["inspection"][2] and math.isfinite(m["jaw_offset_deg"]),
            "Check height and jaw angle.",
        )
        check(
            not inside(m["inspection"], cfg["vision"]["workspace_mm"]),
            "Inspection must be outside the overhead work rectangle.",
        )
        bounds = cfg["rua"]["bounds_mm"]
        check(
            len(bounds) == 3
            and all(
                len(pair) == 2 and all(map(math.isfinite, pair)) and pair[0] < pair[1]
                for pair in bounds
            ),
            "Check all XYZ bounds.",
        )
        check(
            len(m["inspection"]) == 4
            and all(map(math.isfinite, m["inspection"]))
            and all(low <= point <= high for point, (low, high) in zip(m["inspection"], bounds))
            and bounds[2][0] <= m["pick_z"],
            "Inspection or pickup outside bounds.",
        )
        self.validate_reference(cfg["layout"])
        zones = m["zones"]
        for name in ("buffer", "output"):
            check(contains(zones[name], cfg[name], size), name + " lies outside its zone.")
        rects = list(zones.values())
        check(set(zones) <= {"buffer", "output", "supply", "tray"}, "Unexpected zone name.")
        box = cfg.get("box")
        vbox = cfg["vision"].get("box")
        check(bool(box) == bool(vbox), "Configure both toolbox sections or remove both.")
        feeds = [cfg["vision"]]
        if box:
            check(
                box["id"] and 0 < box["tolerance_mm"] <= 5 and box["primitives"],
                "Check lift-off box settings.",
            )
            rects += [box["inside_mm"], vbox["park_mm"]]
            for p in box["primitives"]:
                check(
                    all(
                        math.isfinite(v)
                        for v in (p["yaw_deg"], p["lift_z"], *p["grasp"], *p["release"])
                    )
                    and bounds[2][0] <= min(p["grasp"][2], p["release"][2])
                    and p["lift_z"] <= bounds[2][1],
                    "Lid outside height limits.",
                )
                check(
                    p["name"] == "vertical-lift"
                    and 0 < p["grip"] < m["open"]
                    and p["grasp"][2] < p["lift_z"]
                    and p["release"][2] < p["lift_z"]
                    and inside(p["grasp"], box["inside_mm"])
                    and inside(p["release"], vbox["park_mm"]),
                    "Check lid geometry, jaw widths and lift clearance.",
                )
            if vbox.get("lift"):
                feeds.append(vbox["lift"])
            else:
                check(
                    box.get("operator_lift_check") is True,
                    "Need side or explicit human lift check.",
                )
        for f in feeds:
            if f["source"] == "rua":
                check(f["camera"] in cfg["rua"]["required_cameras"], "Require each Cloud camera.")
        for i, rect in enumerate(rects):
            area = cfg["vision"]["workspace_mm"]
            check(
                rect[0] < rect[2]
                and rect[1] < rect[3]
                and bounds[0][0] <= rect[0] < rect[2] <= bounds[0][1]
                and bounds[1][0] <= rect[1] < rect[3] <= bounds[1][1]
                and inside(rect, area)
                and inside(rect[2:], area)
                and all(separated(rect, b) for b in rects[:i]),
                "Separate zones and fit them inside the workspace and XYZ bounds.",
            )

    async def at_inspection(self, opening):
        x, y, z, angle, measured = await self.rua.tool()
        target = self.motion["inspection"]
        check(
            math.dist([x, y, z], target[:3]) <= 4
            and abs((angle - target[3] + 180) % 360 - 180) <= 5
            and abs(measured - opening) <= 0.05,
            "Check the inspection pose and measured opening with the operator.",
        )

    async def check_empty(self):
        await self.at_inspection(self.motion["open"])
        check(await self.vision.verify_empty(), "Inspection patch must be empty.")

    async def arm(self):
        self.validate()
        await self.check_empty()
        await self.rua.arm()

    async def scan(self, held):
        if self.rua.armed or held:
            profile = self.profile(held)
            await self.at_inspection(profile["grip"] if held else self.motion["open"])
            if held in self.registry:
                check(
                    await self.vision.verify_object(self.registry[held]),
                    "Cannot verify held object.",
                )
            elif held:
                check(await self.vision.verify_held(held), "Cannot verify pen at inspection.")
            else:
                check(await self.vision.verify_empty(), "Unexpected object at inspection.")
        scene = await self.vision.scan()
        self.box_state = scene["box"]
        return dict(scene, held=held)

    async def vertical(self, xy, start, end, yaw, valid=lambda: True):
        count = max(1, math.ceil(abs(end - start) / self.motion["vertical_step_mm"]))
        for n in range(1, count + 1):
            if not valid():
                return False
            await self.rua.move(*xy, start + (end - start) * n / count, yaw)
        return True

    def pen_zone(self, pose):
        size = self.cfg["clearance_size_mm"]
        if any(contains(r, pose, size) for r in self.motion["zones"].values()):
            return
        if self.box_state == "open" and contains(self.cfg["box"]["inside_mm"], pose, size):
            return
        raise Pause("Pen footprint outside approved pickup or drop areas.")

    def profile(self, key):
        if key and key.startswith("@"):
            check(key in self.registry, "No approved profile for this item.")
            return self.cfg["profiles"][key[1:]]
        return {
            "grip": self.motion["pen_grip"],
            "pick_z": self.motion["pick_z"],
            "jaw_offset_deg": self.motion["jaw_offset_deg"],
        }

    async def preflight(self, color, source, target, valid):
        """Check both ends before closing. Each motion still requires its own preview."""
        profile = self.profile(color)
        for pose in (source, target):
            self.pen_zone(pose)
            yaw = (pose[2] + profile["jaw_offset_deg"] + 90) % 180 - 90
            for z in (self.motion["inspection"][2], profile["pick_z"]):
                if not valid():
                    return
                await self.rua.move(*pose[:2], z, yaw, preview_only=True)

    async def transfer_half(self, color, pose, closing, valid):
        profile = self.profile(color)
        self.pen_zone(pose)
        m = self.motion
        height = m["inspection"][2]
        yaw = (pose[2] + profile["jaw_offset_deg"] + 90) % 180 - 90
        xy = pose[:2]
        if not valid():
            return False
        await self.rua.move(*xy, height, yaw)
        # Recheck before descending and before committing to a grip or release.
        await self.vertical(xy, height, profile["pick_z"], yaw, valid)
        changed = valid()
        if changed:
            changed = (
                await self.rua.grip(profile["grip"] if closing else m["open"], valid) is not None
            )
        # A replacement is not a stop. Withdraw vertically even on a changed goal.
        current = await self.rua.tool()
        await self.vertical(xy, current[2], height, yaw)
        await self.rua.move(*m["inspection"])
        return changed

    async def pick(self, color, source, valid):
        return await self.transfer_half(color, source, True, valid)

    async def place(self, color, target, valid):
        return await self.transfer_half(color, target, False, valid)

    def confirm_lift(self):
        if self.lift_check and not self.lift_check.done():
            self.lift_check.set_result(True)
            return "Operator confirmed separated lid."
        return "No lift awaiting verification."

    async def lifted(self):
        if self.cfg["vision"]["box"].get("lift"):
            return await self.vision.verify_lift()
        check(self.cfg["box"].get("operator_lift_check") is True, "Missing lift verifier.")
        self.lift_check = asyncio.get_running_loop().create_future()
        print(
            "LID CHECK · Verify firm handle grasp, lid fully clear, stationary base and clear parking path."
        )
        print("Operator only: type confirm-lift within 20 seconds, or stop.")
        try:
            return await asyncio.wait_for(self.lift_check, 20)
        finally:
            self.lift_check = None

    async def preview_lid(self, p, valid):
        for point in (p["grasp"], p["release"]):
            for height in (p["lift_z"], point[2]):
                if not valid():
                    return
                await self.rua.move(*point[:2], height, p["yaw_deg"], preview_only=True)

    async def open_box(self, primitive, valid):
        p = primitive
        start, end = p["grasp"], p["release"]
        yaw, high = p["yaw_deg"], p["lift_z"]
        await self.rua.move(*start[:2], high, yaw)
        await self.vertical(start[:2], high, start[2], yaw, valid)
        if not valid() or await self.rua.grip(p["grip"], valid) is None:
            await self.vertical(start[:2], (await self.rua.tool())[2], high, yaw)
            await self.rua.move(*self.motion["inspection"])
            return False
        # Once grasped, finish only this lid operation. A stop still interrupts it.
        await self.vertical(start[:2], start[2], high, yaw)
        check(await self.lifted(), "Lid separation unverified. Do not translate.")
        await self.rua.move(*end[:2], high, yaw)
        await self.vertical(end[:2], high, end[2], yaw)
        await self.rua.grip(self.motion["open"])
        await self.vertical(end[:2], end[2], high, yaw)
        await self.rua.move(*self.motion["inspection"])
        return True

    async def stop(self):
        if self.lift_check and not self.lift_check.done():
            self.lift_check.set_result(False)
        await self.rua.stop()

    async def close(self):
        await self.vision.close()
        await self.rua.close()

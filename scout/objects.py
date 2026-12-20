"""Match user language to transient image IDs, then recover a locally approved identity."""

import asyncio
import math
import re
import time

from .candidates import matches, similar
from .planner import Pause


def supported(item, p, cfg):
    # The operator measures height and validates grip force and geometry off-line.
    length, width = cfg["clearance_size_mm"]
    return (
        matches(item, item)
        and p.get("validated") is True
        and 0 < p["length_mm"][0] <= item["length"] <= p["length_mm"][1] <= length
        and 0 < p["width_mm"][0] <= item["width"] <= p["width_mm"][1] <= width
        and 0 < p["height_mm"] < cfg["motion"]["inspection"][2]
        and 0 < p["grip"] < cfg["motion"]["open"]
        and math.isfinite(p["pick_z"])
        and p["pick_z"] < cfg["motion"]["inspection"][2]
        and math.isfinite(p["jaw_offset_deg"])
    )


def unchanged(before, after):
    def close(p, q):
        return math.dist(p[:2], q[:2]) <= 2 and abs((p[2] - q[2] + 90) % 180 - 90) <= 5

    if before["pens"].keys() != after["pens"].keys() or before["box"] != after["box"]:
        return False
    if any(not close(p, after["pens"][c]) for c, p in before["pens"].items()):
        return False
    a, b = before.get("candidates", []), after.get("candidates", [])
    return len(a) == len(b) and all(
        sum(similar(x, y) and close(x["pose"], y["pose"]) for y in b) == 1 for x in a
    )


class Objects:
    def __init__(self, robot, db, cfg):
        self.robot, self.db, self.cfg = robot, db, cfg
        self.registry = db.get("objects", getattr(robot, "training_items", {}))
        self.robot.registry = self.registry
        self.last_scan = None

    def track(self, scene):
        # Keep unapproved objects as obstacles. Attachment to an ID never survives a frame.
        for key, exemplar in self.registry.items():
            hits = [c for c in scene["candidates"] if similar(c, exemplar)]
            if len(hits) != 1:
                continue
            item = hits[0]
            if not supported(item, self.cfg["profiles"][key[1:]], self.cfg):
                continue
            if sum(similar(item, ref) for ref in self.registry.values()) != 1:
                continue
            scene["pens"][key] = item["pose"]
            scene["unknown"].remove(item["obstacle"])
            item["tracked"] = key
        if scene["held"] in self.registry and any(
            similar(self.registry[scene["held"]], c) for c in scene["candidates"]
        ):
            raise Pause("Possible duplicate or missed pickup. Inspect the gripper.")

    def approve(self, args, scene):
        previous = self.last_scan
        match = re.fullmatch(r"(C[1-9][0-9]*) ([a-z][a-z0-9_-]{0,31})", args)
        if (
            not match
            or not previous
            or time.time() - previous["captured"] > 60
            or not unchanged(previous, scene)
        ):
            raise Pause("Use scan first, verify a stationary object and type approve C1 profile.")
        tag, name = match.groups()
        key = "@" + name
        item = next((c for c in previous["candidates"] if c["id"] == tag), None)
        profile = self.cfg.get("profiles", {}).get(name)
        if (
            not profile
            or not item
            or not supported(item, profile, self.cfg)
            or not any(
                matches(item, now) and supported(now, profile, self.cfg)
                for now in scene["candidates"]
            )
        ):
            raise Pause("No validated profile matching this footprint and grasp.")
        if key in self.registry or any(similar(item, c) for c in self.registry.values()):
            raise Pause("Already known or ambiguous. Use a unique prop and profile.")
        self.robot.pen_zone(item["pose"])
        self.registry[key] = item
        self.db.save("operator approved", key, objects=self.registry)
        return f"Remembered {key}. Rescan to verify identity."

    async def resolve(self, query, scene, observe, valid, report):
        items = scene["candidates"]
        if not items:
            raise Pause("No visible objects besides the labelled pens.")
        if self.robot.real:
            from .identify import identify

            if not self.robot.share_images:
                raise Pause("Image sharing is disabled.")
            job = identify(query, self.robot.vision.annotated_jpeg, [c["id"] for c in items])
        else:
            job = self.robot.identify(query, scene)
        task = asyncio.create_task(job)
        try:
            while not task.done():
                await asyncio.wait({task}, timeout=0.05)
                if not valid():
                    return None
            result = task.result()
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        if not valid():
            return None
        item = next((c for c in items if c["id"] == result["id"]), None)
        if not item:
            raise Pause(result["reason"])
        key = item.get("tracked")
        report(f"Identified {result['label']} at {item['id']}")
        if not key:
            raise Pause(f"Recognized {result['label']}. No unique approved grasp for {item['id']}.")
        fresh = await observe()
        if not valid():
            return None
        if not unchanged(scene, fresh) or key not in fresh["pens"]:
            raise Pause("Scene changed during identification. Ask again.")
        self.db.save(
            "matched",
            key,
            last_match={"object": key, "label": result["label"], "observed": fresh["captured"]},
        )
        return key, fresh

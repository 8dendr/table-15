"""Deterministic tabletop. No hardware, cloud, microphone or camera access."""

import asyncio
import copy
import time

from .planner import Pause

DEMO = {
    "setup": "training-1",
    "layout": {"blue": [0, 0, 0], "red": [0, 60, 0], "black": [0, 120, 0]},
    "buffer": [0, 180, 0],
    "output": [0, 240, 0],
    "tolerance_mm": 5,
    "tolerance_deg": 6,
    "clearance_size_mm": [120, 35],
    "box": {
        "id": "lift-box",
        "base": [200, 240],
        "tolerance_mm": 4,
        "park": [390, 220],
        "inside_mm": [120, 140, 270, 220],
        "primitives": [{"name": "vertical-lift", "handle": [180, 160]}],
    },
}


class Table:
    real = False

    def __init__(self, memory, delay=0.3):
        self.db, self.delay = memory, delay
        self.state = memory.get(
            "mock",
            {
                "pens": {"blue": [0, 60, 0], "red": [0, 0, 0]},
                "held": None,
                "hidden": {"black": [200, 180, 0]},
                "box": "closed",
                "park_clear": True,
                "unknown": [],
                "base": [200, 240],
                "handle": [180, 160],
            },
        )
        self.stopped = False
        self.moves = []

    async def scan(self, held):
        await asyncio.sleep(0)
        return dict(copy.deepcopy(self.state), captured=time.time())

    async def arm(self):
        self.stopped = False

    async def stop(self):
        self.stopped = True

    async def close(self):
        pass

    async def stage(self, name):
        self.moves.append(name)
        await asyncio.sleep(self.delay)
        if self.stopped:
            raise Pause("Stopped.")

    async def pick(self, color, source, valid):
        await self.stage("approach " + color)
        if not valid():
            return False
        self.state["pens"].pop(color)
        self.state["held"] = color
        self.db.save("simulation", "grip", mock=self.state)
        await self.stage("lift " + color)
        return True

    async def place(self, color, target, valid):
        await self.stage("lower " + color)
        if not valid():
            return False
        self.state["pens"][color] = target
        self.state["held"] = None
        self.db.save("simulation", "release", mock=self.state)
        await self.stage("withdraw " + color)
        return True

    async def open_box(self, primitive, valid):
        await self.stage("grasp handle")
        if not valid():
            return False
        await self.stage("lift lid vertically")
        await self.stage("verify separation")
        await self.stage("park lid")
        self.state["box"] = "open"
        self.state["handle"] = [390, 220]
        self.state["pens"].update(self.state.pop("hidden", {}))
        self.db.save("simulation", "open", mock=self.state)
        return True


def mixed_config():
    profile = {
        "length_mm": [30, 55],
        "width_mm": [12, 25],
        "height_mm": 10,
        "pick_z": 8,
        "grip": 0.3,
        "jaw_offset_deg": 90,
        "validated": True,
    }
    return dict(
        DEMO,
        setup="mixed",
        motion={"open": 0.9, "inspection": [0, 0, 90, 0]},
        profiles={"eraser": profile, "sponge": profile},
        vision={"mixed": True},
    )


class MixedTable(Table):
    """Fictional object measurements and scripted semantic matches, offline."""

    def __init__(self, memory, delay=0.3):
        super().__init__(memory, delay)
        if not memory.get("mock"):
            self.state.update(
                pens={**DEMO["layout"], "@eraser": [160, 0, 0], "@sponge": [160, 80, 0]},
                hidden={},
                box="absent",
            )
        self.training_items = {key: self.item(key, [0, 0, 0]) for key in ("@eraser", "@sponge")}

    def item(self, key, pose):
        bgr = {"@eraser": [0.6, 0.4, 0.9], "@sponge": [0.1, 0.9, 0.9], "@mug": [0.2, 0.3, 0.4]}[key]
        return {
            "pose": pose,
            "length": 40,
            "width": 20,
            "area": 800,
            "valid": True,
            "descriptor": bgr * 3 + [1, 1, 0.7],
            "obstacle": pose[:2] + [23],
        }

    async def scan(self, held):
        scene = await super().scan(held)
        items = []
        for key in list(scene["pens"]):
            if key.startswith("@"):
                item = self.item(key, scene["pens"].pop(key))
                items.append(dict(item, id=f"C{len(items) + 1}", mock_name=key[1:]))
                scene["unknown"].append(item["obstacle"])
        scene["candidates"] = items
        return scene

    async def identify(self, query, scene):
        await asyncio.sleep(self.delay)
        wanted = (
            "eraser"
            if query in ("the one beside the blue pen", "one beside the blue pen")
            else query.split()[-1]
        )
        for item in scene["candidates"]:
            if item["mock_name"] == wanted:
                return {"id": item["id"], "label": wanted, "reason": "simulated"}
        return {
            "id": None,
            "label": "",
            "reason": "No unique simulated match. Try eraser or sponge.",
        }

"""One worker owns the arm. Voice and keyboard only update a versioned goal."""

import asyncio
import math
import re
import time

from .errors import StationError
from .objects import Objects, unchanged
from .planner import Pause, arrange, clear, near, validate_layout
from .voice import description

ADMIN = {"arm", "reset", "teach", "scan", "reconcile", "approve", "identify"}


class Scout:
    def __init__(self, robot, memory, config, emit=print):
        self.robot, self.db, self.cfg, self.emit = robot, memory, config, emit
        self.layout = memory.get("layout", config["layout"])
        validate_layout(self.layout, config)
        self.colors = list(self.layout)
        mixed = config.get("vision", {}).get("mixed")
        self.objects = (
            Objects(robot, memory, config) if mixed is True or isinstance(mixed, dict) else None
        )
        self.version = memory.get("owner", 0) + 1
        self.goal = None
        self.ready = asyncio.Event()
        self.idle = asyncio.Event()
        self.idle.set()
        self.stopping = None
        self.latched = memory.get("latched", False) or bool(memory.get("pending"))
        if robot.real and memory.get("held"):
            self.latched = True
        self.armed = not robot.real and not self.latched
        self.message = "Idle. Request a scan."
        self.key = config["setup"] + "/" + config.get("box", {}).get("id", "none")

    def report(self, message):
        self.message = message
        self.emit(message)

    def status(self):
        return (
            f"{'STOPPED' if self.latched else 'armed' if self.armed else 'read only'}"
            f" | {self.message} | last held: {self.db.get('held')} | "
            f"delivered: {self.db.get('out')}"
        )

    def submit(self, text):
        words = re.findall("[a-z]+", text.lower())
        if "stop" in words or "halt" in words:
            self.stop()
            return "STOP latched. Check the arm and physical cutoff."
        if "status" in words:
            return self.status()
        colors = set(words).intersection(self.colors)
        if len(colors) == 1 and set(words).issubset(
            set(self.colors)
            | {
                "please",
                "can",
                "you",
                "get",
                "me",
                "the",
                "pen",
                "one",
                "instead",
                "bring",
                "a",
                "fetch",
                "actually",
            }
        ):
            task = "get", colors.pop()
        elif words in (
            ["arrange"],
            ["return"],
            ["scan"],
            ["arm"],
            ["reset"],
            ["teach"],
            ["reconcile"],
        ):
            task = words[0], None
        elif self.objects and text.startswith("approve ") and self.robot.real and not self.armed:
            task = "approve", text[8:].strip()
        elif self.objects:
            inspect = text.startswith("identify ")
            query = re.sub(r"^(?:get|bring|find|fetch|identify) (?:me )?", "", text.lower().strip())
            if query == text.lower().strip() and not query.startswith(("the ", "one ")):
                return "Describe an item with get or find."
            query = description(query, None)
            if not query:
                return "Please name one object."
            task = ("identify" if inspect else "find"), query
        else:
            return "Use arrange, get COLOR, return, scan, status or stop."
        action = task[0]
        if action == "find" and self.robot.real and not self.robot.share_images:
            return "Image sharing is disabled. No mixed-object pickup."
        if self.latched and action not in ("reset", "scan", "reconcile"):
            return "STOP latched. Inspect and reset manually."
        if action in ADMIN:
            if not self.idle.is_set():
                return "Busy. Wait for a checkpoint or use stop."
        elif not self.armed or (self.goal and self.goal[0] in ADMIN):
            return "Not available for motion. Check status."
        self.version += 1
        self.goal = task
        self.idle.clear()
        self.db.save("intent", f"{self.version} {task}")
        self.ready.set()
        return f"Requested {action} {task[1] or ''}".strip()

    def stop(self):
        self.version += 1
        self.latched, self.armed, self.goal = True, False, None
        self.idle.clear()
        if not self.stopping or self.stopping.done():
            self.stopping = asyncio.create_task(self._stop())
        self.db.save("stop", "latched", latched=True)
        self.ready.set()

    async def _stop(self):
        try:
            await self.robot.stop()
            return True
        except Exception:  # noqa: BLE001 - fail closed across SDK and device errors
            self.report("STOP not confirmed! Use the physical cutoff and get the operator.")
            return False

    async def run(self):
        while True:
            await self.ready.wait()
            self.ready.clear()
            version = self.version
            try:
                if self.goal:
                    await self.execute(*self.goal, version)
            except Exception as exc:  # noqa: BLE001 - fail closed across SDK and device errors
                note = (
                    str(exc)
                    if isinstance(exc, (Pause, StationError))
                    else type(exc).__name__ + " (inspect station)"
                )
                if (
                    self.db.get("pending")
                    or not isinstance(exc, Pause)
                    or (self.robot.real and self.armed)
                ):
                    self.stop()
                self.db.save("pause", note)
                self.report("Paused: " + note)
            finally:
                if self.stopping and not self.stopping.done():
                    await self.stopping
                if self.version == version or not self.goal:
                    self.goal = None
                    self.idle.set()

    async def observe(self):
        try:
            scene = await self.robot.scan(self.db.get("held"))
        except (RuntimeError, TimeoutError):
            self.db.save("observation failed", self.key, skill=None)
            raise
        if not 0 <= time.time() - scene["captured"] <= min(self.cfg.get("max_age_s", 5), 5):
            raise Pause("Stale observation.")
        for p in scene["pens"].values():
            if len(p) != 3 or not all(map(math.isfinite, p)):
                raise Pause("Invalid pen position.")
        if self.objects:
            self.objects.track(scene)
        self.db.save("observed", list(scene["pens"]), scene=scene)
        return scene

    async def execute(self, action, color, version):
        def valid():
            return self.version == version

        if action in ADMIN:
            if action == "reconcile":
                if not self.latched:
                    raise Pause("Stop and have the operator restore the reference tray first.")
                if self.robot.real:
                    await self.robot.check_empty()
                scene = await self.robot.scan(None)
                if (
                    not valid()
                    or scene["held"]
                    or scene["unknown"]
                    or set(scene["pens"]) != set(self.layout)
                    or any(not near(scene["pens"][c], p, self.cfg) for c, p in self.layout.items())
                ):
                    raise Pause(
                        "Reconcile requires the verified full reference tray and empty jaws."
                    )
                self.db.save(
                    "operator reconciled",
                    scene["captured"],
                    scene=scene,
                    pending=None,
                    held=None,
                    out=None,
                    target=None,
                    origin=None,
                    return_slot=None,
                )
                self.report("Reference restored. Reset manually.")
                return
            scene = await self.observe()
            if not valid():
                return
            if action == "scan":
                if self.objects:
                    self.objects.last_scan = scene
                    for item in scene["candidates"]:
                        self.emit(
                            f"{item['id']} at {item['pose']} · {item['length']:.1f} by {item['width']:.1f} mm · {item.get('tracked', 'unapproved')}"
                        )
                self.report(
                    f"Observed {scene['pens']} | box {scene['box']} | unknown {scene['unknown']}"
                )
            elif action == "approve":
                if self.armed or self.db.get("out") or self.db.get("held"):
                    raise Pause("Approve only while disarmed with no outstanding pickups.")
                self.report(self.objects.approve(color, scene))
            elif action == "identify":
                await self.objects.resolve(color, scene, self.observe, valid, self.report)
            elif action == "reset":
                if self.stopping and not await self.stopping:
                    raise Pause("Stop unconfirmed. Get operator assistance.")
                if scene["held"] or self.db.get("held") or self.db.get("pending"):
                    raise Pause("Reconcile interrupted transfer manually before reset.")
                if not self.robot.real:
                    await self.robot.arm()
                if not valid():
                    return
                self.latched = False
                self.armed = not self.robot.real
                self.db.save("reset", "operator", latched=False)
                self.report("Reset. Check station before arming.")
            elif action == "arm":
                if self.db.get("pending") or scene["held"] or self.db.get("held"):
                    raise Pause("Reconcile gripper first.")
                await self.robot.arm()
                if not valid():
                    await self.robot.stop()
                if valid():
                    self.armed = True
                    self.report("Supervised control armed. No task running.")
            else:
                if scene["held"] or scene["unknown"] or self.db.get("out"):
                    raise Pause("Teach only on a clear reference tray with an empty gripper.")
                layout = {c: scene["pens"].get(c) for c in self.colors}
                if not all(layout.values()):
                    raise Pause("All pens must be visible.")
                validate_layout(layout, self.cfg)
                if self.robot.real:
                    self.robot.validate_reference(layout)
                self.db.save("taught", layout, layout=layout)
                self.layout = layout
                self.report(f"Saved reference {layout}")
            return

        for _ in range(6 * len(self.colors) + 8):
            if not valid():
                return
            scene = await self.observe()
            if not valid():
                return
            held, out = self.db.get("held"), self.db.get("out")
            pens = scene["pens"]
            if scene["held"] != held or held in pens:
                raise Pause("Gripper state disagrees with memory. Inspect before continuing.")
            if held:
                origin = self.db.get("origin")
                target = self.db.get("target") if self.db.get("owner") == version else origin
                if action == "get" and color == held:
                    target = self.cfg["output"]
                await self.place(held, target, scene, valid)
                continue
            if out:
                if out not in pens or not near(pens[out], self.cfg["output"], self.cfg):
                    raise Pause(f"Cannot verify {out} at output. Restore it before return.")
                if action == "get" and out == color:
                    self.report(f"Verified {color} at output.")
                    return
                await self.pick(
                    out,
                    self.db.get("return_slot"),
                    scene,
                    version,
                    valid,
                    origin=self.db.get("return_slot"),
                )
                continue
            if action == "return":
                self.report("No outstanding delivery.")
                return
            if action == "find":
                result = await self.objects.resolve(color, scene, self.observe, valid, self.report)
                if not result or not valid():
                    return
                color, scene = result
                pens = scene["pens"]
                action = "get"
            required = [color] if action == "get" else self.colors
            missing = [c for c in required if c not in pens]
            if missing:
                if scene["box"] != "closed":
                    raise Pause(f"Missing {missing}. Inspect supply, box or occlusions.")
                await self.open_box(scene, valid)
                continue
            if action == "get" and near(pens[color], self.cfg["output"], self.cfg):
                raise Pause("Item already at output without a saved origin. Ask the operator.")
            task = (
                (color, self.cfg["output"])
                if action == "get"
                else arrange(scene, self.layout, self.cfg)
            )
            if task is None:
                self.report("Verified reference layout.")
                return
            await self.pick(*task, scene, version, valid)
        raise Pause("No convergence. Check the tray.")

    async def pick(self, color, target, scene, version, valid, origin=None):
        source = scene["pens"][color]
        if not clear(source, scene, self.cfg, color) or not clear(target, scene, self.cfg, color):
            raise Pause(f"Blocked pickup or destination for {color}.")
        if self.robot.real:
            await self.robot.preflight(color, source, target, valid)
            if not valid():
                return
            fresh = await self.observe()
            if not valid():
                return
            if (
                not unchanged(scene, fresh)
                or fresh["held"]
                or not clear(source, fresh, self.cfg, color)
                or not clear(target, fresh, self.cfg, color)
            ):
                raise Pause("Source or destination changed during preview.")
        self.report(f"Picking {color} from {source}")
        self.db.save("pick", color, pending=["pick", color], origin=origin or source, target=target)
        taken = await self.robot.pick(color, source, valid)
        if taken:
            self.db.save("lift", color, held=color, owner=version, out=None)
        check = await self.observe()
        if taken and (check["held"] != color or color in check["pens"]):
            raise Pause("Cannot confirm grip.")
        if not taken and (check["held"] or color not in check["pens"]):
            raise Pause("Aborted pick needs inspection.")
        self.db.save("grip checked", color, pending=None)
        if taken:
            self.report(f"Holding {color}")

    async def place(self, color, target, scene, valid):
        if not clear(target, scene, self.cfg):
            raise Pause(f"Blocked return or destination for {color}. Keep the arm supervised.")
        self.report(f"Placing {color} at {target}")
        self.db.save("place", color, pending=["place", color])
        released = await self.robot.place(color, target, valid)
        if not released:
            self.db.save("reroute", color, pending=None)
            return
        self.db.save("release", color, held=None)
        after = await self.observe()
        if (
            after["held"]
            or color not in after["pens"]
            or not near(after["pens"][color], target, self.cfg)
        ):
            raise Pause("Release unverified. Inspect destination.")
        delivery = target == self.cfg["output"]
        self.db.save(
            "verified",
            f"{color} {target}",
            pending=None,
            out=color if delivery else None,
            return_slot=self.db.get("origin") if delivery else None,
        )
        self.report(f"Verified {color} at {target}")

    async def open_box(self, scene, valid):
        box = self.cfg.get("box")
        skill = self.db.get("skill")

        def matches(a, b):
            return a and b and math.dist(a, b) <= box["tolerance_mm"]

        if not box or not matches(scene["base"], box["base"]):
            self.db.save("invalidated", self.key, skill=None)
            raise Pause("Toolbox unavailable or shifted.")
        options = [
            p
            for p in box["primitives"]
            if p["name"] == "vertical-lift" and matches(scene["handle"], p["handle"])
        ]
        if len(options) != 1 or (skill and skill != [self.key, options[0]]):
            self.db.save("invalidated", self.key, skill=None)
            raise Pause("Check approved handle geometry.")
        if not scene.get("park_clear") or scene["unknown"]:
            raise Pause("Clear the lid park and unknown obstacles before opening.")
        primitive = options[0]
        if self.robot.real:
            await self.robot.preview_lid(primitive, valid)
            if not valid():
                return
            fresh = await self.observe()
            if not valid():
                return
            if (
                fresh["box"] != "closed"
                or not fresh["park_clear"]
                or fresh["unknown"]
                or not matches(fresh["handle"], primitive["handle"])
                or not matches(fresh["base"], box["base"])
                or not unchanged(scene, fresh)
            ):
                self.db.save("invalidated", self.key, skill=None)
                raise Pause("Toolbox scene changed during preview.")
        mode = "reuse" if skill else "discover"
        self.report(f"Box {mode}: vertical lift, verify and park")
        self.db.save(mode, self.key, skill=None, pending=["lid", self.key])
        opened = await self.robot.open_box(primitive, valid)
        if not opened:
            self.db.save("aborted", "lid", pending=None)
            return
        after = await self.observe()
        x1, y1, x2, y2 = box["inside_mm"]
        visible = [
            c
            for c, p in after["pens"].items()
            if c not in scene["pens"] and x1 <= p[0] <= x2 and y1 <= p[1] <= y2
        ]
        if (
            after["held"]
            or after["box"] != "open"
            or not matches(after["base"], scene["base"])
            or not matches(after["handle"], box["park"])
            or not visible
            or after["unknown"]
        ):
            raise Pause("Lid park, fixed base or newly visible contents unverified.")
        self.db.save("skill verified", self.key, pending=None, skill=[self.key, primitive])

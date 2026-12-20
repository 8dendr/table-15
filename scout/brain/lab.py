"""Run Scout on a disposable tabletop, with a durable and shareable vocabulary."""

import asyncio
import time
from collections import deque
from contextlib import suppress

from ..controller import Scout
from ..mock import DEMO, Table
from ..store import Memory
from .knowledge import MAX_STEPS, Knowledge, forget, teach


def suggestion(events, cards, node):
    """Offer a name for a repeated local sequence. Never auto-save or run it."""
    recent = []
    for event in reversed(events):
        if event["kind"] != "simulation" or event["node"] != node:
            continue
        data = event["payload"]
        steps = data.get("steps")
        if (
            data.get("status") != "verified"
            or not isinstance(steps, list)
            or len(steps) != 1
            or steps[0] not in ["arrange", "return", "get blue", "get red", "get black"]
        ):
            break
        recent.append(steps[0])
        if len(recent) == 8:
            break
    for n in (2, 3, 4):
        steps = recent[:n][::-1]
        if len(steps) == n and len(set(steps)) > 1 and recent[:n] == recent[n : n * 2]:
            return [] if any(c["steps"] == steps for c in cards) else steps
    return []


class Lab:
    def __init__(self, store, delay=0.48):
        self.store, self.delay = store, delay
        self.messages = deque(maxlen=60)
        self.recording = self.active = self.watcher = None
        self.voice = None
        self._start()

    def _start(self):
        self.db = Memory(":memory:")
        self.table = Table(self.db, self.delay)
        self.bot = Scout(self.table, self.db, DEMO, emit=lambda _: None)
        self.worker = asyncio.create_task(self.bot.run())

    async def close(self):
        for task in (self.watcher, self.worker):
            if task:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
        self.db.close()

    def say(self, text, role="scout"):
        self.messages.append({"text": text, "role": role, "ts": time.time()})

    def knowledge(self):
        return Knowledge(self.store.events(), self.bot.colors)

    def snapshot(self):
        events = self.store.events()
        cards = Knowledge(events, self.bot.colors).cards()
        sync = self.store.status()
        runs = [e for e in events if e["kind"] == "simulation"]
        for c in cards:
            uses = [r for r in runs if r["payload"].get("card_id") == c["id"]]
            c["runs"] = len(uses)
            c["verified"] = sum(r["payload"].get("status") == "verified" for r in uses)
        state = self.table.state
        busy = bool(self.active) or not self.bot.idle.is_set()
        phase = "Ready"
        if busy:
            phase = self.table.moves[-1] if self.table.moves else "Checking table"
        if self.bot.latched:
            phase = "Stopped"
        elif not busy and self.bot.message.startswith("Paused:"):
            phase = "Paused"
        return {
            "sync": sync,
            "voice": self.voice,
            "cards": cards,
            "messages": list(self.messages),
            "activity": [
                e for e in reversed(events) if e["kind"] in ("teach", "forget", "simulation")
            ][:100],
            "counts": {
                "runs": len(runs),
                "verified": sum(r["payload"].get("status") == "verified" for r in runs),
            },
            "suggestion": suggestion(events, cards, sync["node"]),
            "scene": {
                "pens": state["pens"],
                "held": state["held"],
                "out": self.db.get("out"),
                "box": state["box"],
                "layout": self.bot.layout,
                "action": phase.capitalize(),
            },
            "recording": self.recording,
            "stopped": self.bot.latched,
            "busy": busy,
            "current": self.active,
        }

    def request(self, action, text=""):
        if not isinstance(text, str) or len(text) > 512 or not text.isprintable():
            raise ValueError("Use one short line.")
        text = text.strip()
        if action == "teach":
            result = self.knowledge().interpret(text)
            if not result["change"] or result["change"]["kind"] != "teach":
                raise ValueError(
                    result["reply"] if not result["steps"] else "Provide a teaching phrase."
                )
            self.store.append(**result["change"])
            self.say(result["reply"])
            return
        if action == "say":
            if not text:
                raise ValueError("Enter a message.")
            self.say(text, "user")
            if text.lower().rstrip("!.") in ("stop", "halt", "please stop"):
                action = "stop"
            else:
                result = self.knowledge().interpret(text)
                if result["change"]:
                    self.store.append(**result["change"])
                if result["steps"]:
                    self._run(result["steps"], result["card_id"], result["reply"])
                else:
                    self.say(result["reply"])
                return
        if action == "stop":
            self.bot.stop()
            self._interrupt()
            self.recording = None
            self.say("Simulation stopped. Reset the table to start again.")
        elif action == "reset":
            if self.active or not self.bot.idle.is_set() or self.recording:
                raise ValueError("Wait for this step and finish recording first.")
            self.worker.cancel()
            self.db.close()
            self._start()
            self.say("Table reset. Your saved memories are still here.")
        elif action in ("use", "forget"):
            card = next((c for c in self.knowledge().cards() if c["id"] == text), None)
            if card is None:
                raise ValueError("This memory changed. Check the latest version.")
            if action == "forget":
                self.store.append(**forget(card))
                self.say(f"Forgot {card['name']}.")
            else:
                self.say(f"Use {card['name']}", "user")
                self._run(card["steps"], card["id"], f"Using {card['name']} — {card['value']}.")
        elif action == "record":
            if self.active or self.bot.latched or self.recording:
                raise ValueError("Start a demonstration when the simulator is ready.")
            name = teach("routine", text, ["arrange"])["payload"]["name"]
            if name.removesuffix(" pen") in self.bot.colors or any(
                c["name"] == name and c["kind"] == "routine" for c in self.knowledge().cards()
            ):
                raise ValueError("Choose a new routine name.")
            self.recording = {"name": name, "steps": []}
            self.say("Recording " + name + ". Show me the steps one at a time, then choose Save.")
        elif action == "cancel" and self.recording:
            self.recording = None
            self.say("Recording discarded.")
        elif action == "save" and self.recording:
            if self.active:
                raise ValueError("Wait for the last step to finish.")
            name = self.recording["name"]
            if any(c["name"] == name and c["kind"] == "routine" for c in self.knowledge().cards()):
                raise ValueError("That name was just saved. Cancel and choose another name.")
            self.store.append(**teach("routine", name, self.recording["steps"]))
            self.recording = None
            self.say(f"Saved {name}. Try “Run {name}”.")
        else:
            raise ValueError("That control is unavailable.")

    def _interrupt(self):
        if self.active:
            self.watcher.cancel()
            self._finish("interrupted")

    def _run(self, steps, card_id, reply):
        if self.bot.latched:
            self.say("Reset the stopped table before running another request.")
            return
        if self.recording and (len(steps) != 1 or len(self.recording["steps"]) >= MAX_STEPS):
            self.say("Demonstrate one command at a time, up to 12 steps.")
            return
        self._interrupt()
        self.say(reply)
        self.active = {"steps": steps, "card_id": card_id, "completed": 0}
        # Submit synchronously so a correction supersedes the old goal immediately.
        self.bot.submit(steps[0])
        self.watcher = asyncio.create_task(self._watch())

    async def _watch(self):
        for index, step in enumerate(self.active["steps"]):
            if index:
                self.bot.submit(step)
            await self.bot.idle.wait()
            if self.bot.latched or self.bot.message.startswith("Paused:"):
                self.say(self.bot.message)
                self._finish("paused")
                return
            self.active["completed"] += 1
            if self.recording:
                self.recording["steps"].append(step)
        self.say(self.bot.message)
        self._finish("verified")

    def _finish(self, status):
        self.store.append("simulation", {**self.active, "status": status})
        self.active = None

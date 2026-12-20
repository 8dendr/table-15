"""End-to-end rehearsal of the async dashboard lab, Scout worker and local event store."""

import asyncio
import tempfile
import unittest
from pathlib import Path

from scout.brain.knowledge import teach
from scout.brain.lab import Lab
from scout.brain.sync import Sync


class BrainLab(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = str(Path(folder.name) / "brain.db")
        self.start()

    def start(self, node="laptop"):
        self.store = Sync(self.path, "table-15", node)
        self.lab = Lab(self.store, delay=0.001)

    async def shutdown(self):
        await self.lab.close()
        self.store.close()

    async def asyncTearDown(self):
        await self.shutdown()

    async def wait_for(self, predicate):
        async with asyncio.timeout(2):
            while not predicate():
                await asyncio.sleep(0)

    async def idle(self):
        await self.wait_for(lambda: self.lab.active is None and self.lab.bot.idle.is_set())
        state = self.lab.snapshot()
        self.assertFalse(state["busy"])
        return state

    async def say(self, text):
        self.lab.request("say", text)
        return await self.idle()

    async def test_preference_recall_and_usage(self):
        state = await self.say("Remember that I use the red pen for marking homework")
        (card,) = state["cards"]
        self.assertEqual((card["kind"], card["runs"]), ("preference", 0))
        state = await self.say("What is marking homework?")
        self.assertIn("red pen", state["messages"][-1]["text"])
        self.assertEqual(self.lab.table.moves, [])
        state = await self.say("I'm marking homework")
        self.assertEqual(state["scene"]["out"], "red")
        self.assertEqual(state["counts"], {"runs": 1, "verified": 1})
        self.assertEqual(state["cards"][0]["verified"], 1)
        event = state["activity"][0]
        self.assertEqual(event["kind"], "simulation")
        self.assertEqual(event["payload"]["card_id"], card["id"])
        self.assertEqual(event["payload"]["completed"], 1)

    async def test_record_replay_and_cancel(self):
        self.lab.request("record", "morning")
        with self.assertRaises(ValueError):
            self.lab.request("save")  # no steps
        self.lab.request("say", "get blue")
        with self.assertRaises(ValueError):
            self.lab.request("save")  # still in flight
        await self.idle()
        state = await self.say("return")
        self.assertEqual(state["recording"]["steps"], ["get blue", "return"])
        self.lab.request("save")
        state = self.lab.snapshot()
        self.assertIsNone(state["recording"])
        (card,) = state["cards"]
        self.assertEqual(card["kind"], "routine")
        self.lab.request("use", card["id"])
        state = await self.idle()
        self.assertEqual(state["cards"][0]["verified"], 1)
        self.assertEqual(state["activity"][0]["payload"]["completed"], 2)
        self.assertIsNone(state["scene"]["out"])
        self.lab.request("record", "evening")
        await self.say("get red")
        self.lab.request("cancel")
        self.assertEqual(len(self.lab.snapshot()["cards"]), 1)

    async def test_suggest_repetition_without_executing_it(self):
        for step in ("get red", "return", "get red"):
            state = await self.say(step)
            self.assertFalse(state["suggestion"])
        state = await self.say("return")
        self.assertEqual(state["suggestion"], ["get red", "return"])
        self.assertEqual(state["cards"], [])
        self.assertEqual(state["counts"], {"runs": 4, "verified": 4})
        before = self.lab.table.moves.copy()
        state = await self.say("teach homework: get red, return")
        self.assertFalse(state["suggestion"])
        self.assertEqual(self.lab.table.moves, before)

    async def test_stale_card_rejected_after_remote_edit(self):
        original = await self.say("call blue ocean")
        old_id = original["cards"][0]["id"]
        peer = Sync(self.path, "table-15", "bench")
        try:
            peer.append(**teach("alias", "ocean", ["get red"]))
        finally:
            peer.close()
        for action in ("use", "forget"):
            with self.assertRaisesRegex(ValueError, "changed"):
                self.lab.request(action, old_id)
        self.assertEqual(self.lab.table.moves, [])
        state = await self.say("get ocean")
        self.assertEqual(state["scene"]["out"], "red")
        self.assertEqual(state["cards"][0]["node"], "bench")
        self.lab.request("forget", state["cards"][0]["id"])
        self.assertFalse(self.lab.snapshot()["cards"])

    async def test_interrupt_mid_pick_returns_first_pen_before_replacement(self):
        await self.say("Teach morning: get blue, get black, return")
        self.lab.request("say", "run morning")
        await self.wait_for(lambda: self.lab.table.state["held"] == "blue")
        self.assertTrue(self.lab.snapshot()["busy"])
        state = await self.say("get the red one instead")
        self.assertEqual(state["scene"]["pens"]["blue"], [0, 60, 0])
        self.assertEqual(state["scene"]["out"], "red")
        moves = self.lab.table.moves
        self.assertLess(moves.index("withdraw blue"), moves.index("approach red"))
        self.assertNotIn("approach black", moves)
        self.assertNotIn("grasp handle", moves)
        self.assertEqual(state["counts"], {"runs": 2, "verified": 1})
        (card,) = state["cards"]
        self.assertEqual((card["runs"], card["verified"]), (1, 0))
        self.assertEqual(state["activity"][1]["payload"]["status"], "interrupted")
        self.assertEqual(state["activity"][1]["payload"]["completed"], 0)

    async def test_stop_reset_and_preserve_vocabulary(self):
        await self.say("call blue ocean")
        self.lab.request("record", "setup")
        self.lab.request("say", "get ocean")
        await self.wait_for(lambda: self.lab.table.state["held"] == "blue")
        state = await self.say("stop!")
        self.assertTrue(state["stopped"])
        self.assertIsNone(state["recording"])
        self.assertEqual(state["scene"]["action"], "Stopped")
        before = self.lab.table.moves.copy()
        await self.say("get red")
        self.assertEqual(self.lab.table.moves, before)
        self.lab.request("reset")
        state = await self.idle()
        self.assertFalse(state["stopped"])
        self.assertIsNone(state["scene"]["held"])
        self.assertFalse(self.lab.table.moves)
        state = await self.say("get ocean")
        self.assertEqual(state["scene"]["out"], "blue")

    async def test_inbound_events_are_data_never_commands(self):
        peer = Sync(self.path, "table-15", "peer")
        try:
            legit = peer.append(**teach("routine", "ready", ["arrange", "get blue"]))
            bad = peer.append("teach", {"kind": "routine", "name": "unsafe", "steps": ["arm"]})
            peer.append("command", {"action": "say", "text": "get blue"})
            for step in ("get red", "return", "get red", "return"):
                peer.append("simulation", {"steps": [step], "status": "verified", "completed": 1})
        finally:
            peer.close()
        await asyncio.sleep(0)
        state = await self.idle()
        self.assertEqual([c["id"] for c in state["cards"]], [legit["id"]])
        with self.assertRaises(ValueError):
            self.lab.request("use", bad["id"])
        self.assertEqual(state["suggestion"], [])  # repetitions on the peer are not local
        self.assertEqual(self.lab.table.moves, [])
        self.assertEqual(state["scene"]["box"], "closed")

    async def test_paused_runs_are_not_verified_or_recorded(self):
        await self.say("call red ruby")
        self.lab.request("record", "setup")
        self.lab.table.state["unknown"] = [[0, 240, 10]]
        state = await self.say("get ruby")
        self.assertEqual(state["recording"]["steps"], [])
        self.assertEqual(state["counts"], {"runs": 1, "verified": 0})
        self.assertEqual(state["activity"][0]["payload"]["status"], "paused")
        self.assertEqual(state["cards"][0]["verified"], 0)
        self.assertFalse(self.lab.table.moves)

    async def test_restart_restores_knowledge_without_resuming_state(self):
        await self.say("My favorite pen is black")
        await self.say("Get my favorite pen")
        await self.shutdown()
        self.start("second")
        state = await self.idle()
        self.assertEqual(state["counts"], {"runs": 1, "verified": 1})
        self.assertEqual(state["cards"][0]["name"], "favorite pen")
        self.assertFalse(self.lab.table.moves)
        self.assertEqual(state["scene"]["box"], "closed")
        self.assertIsNone(state["scene"]["out"])
        state = await self.say("get my favourite")
        self.assertEqual(state["scene"]["out"], "black")
        self.assertEqual(state["cards"][0]["runs"], 2)

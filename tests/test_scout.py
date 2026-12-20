import asyncio
import unittest

from scout.controller import Scout
from scout.mock import DEMO, Table
from scout.store import Memory


class Demo(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db = Memory(":memory:")
        self.start()

    def start(self):
        self.table = Table(self.db, 0.001)
        self.bot = Scout(self.table, self.db, DEMO, lambda msg: None)
        self.worker = asyncio.create_task(self.bot.run())

    async def asyncTearDown(self):
        self.worker.cancel()
        await asyncio.gather(self.worker, return_exceptions=True)
        self.db.close()

    async def send(self, text):
        self.bot.submit(text)
        await asyncio.wait_for(self.bot.idle.wait(), 2)

    async def test_sort(self):
        await self.send("arrange")
        self.assertEqual(self.table.state["pens"], DEMO["layout"])
        self.assertIn(("verified", "blue [0, 180, 0]"), self.db.history())
        n = len(self.table.moves)
        await self.send("arrange")
        self.assertEqual(len(self.table.moves), n)

    async def test_interrupt_lift(self):
        self.bot.submit("get me the blue pen")
        async with asyncio.timeout(1):
            while not self.table.state["held"]:
                await asyncio.sleep(0)
        await self.send("get me the red one instead")
        self.assertEqual(self.db.get("out"), "red")
        self.assertEqual(self.table.state["pens"]["blue"], [0, 60, 0])
        self.assertLess(
            self.table.moves.index("withdraw blue"), self.table.moves.index("approach red")
        )

    async def test_stale(self):
        self.bot.submit("get blue")
        await self.send("get red")
        self.assertNotIn("approach blue", self.table.moves)

    async def test_missing(self):
        self.table.state["box"] = "absent"
        await self.send("get black")
        self.assertIn("Missing", self.bot.message)
        self.assertFalse(self.table.moves)

    async def test_blocked_return(self):
        await self.send("get blue")
        self.table.state["unknown"] = [[0, 60, 15]]
        await self.send("get red")
        self.assertIn("Blocked", self.bot.message)
        self.assertEqual(self.db.get("out"), "blue")

    async def test_stop(self):
        self.bot.submit("get blue")
        await self.send("stop")
        await self.send("get red")
        self.assertTrue(self.bot.latched)
        self.assertFalse(self.table.moves)

    async def restart(self):
        self.worker.cancel()
        await asyncio.gather(self.worker, return_exceptions=True)
        self.start()
        await self.send("scan")
        self.assertFalse(self.table.moves)

    async def test_reuse_verified_skill(self):
        await self.send("arrange")
        self.assertEqual(self.db.get("skill")[0], "training-1/lift-box")
        # Operator restores a closed, shuffled fixture with black inside between runs.
        fresh = Memory(":memory:")
        self.db.save("fixture", "reset", mock=Table(fresh).state)
        fresh.close()
        await self.restart()
        await self.send("arrange")
        self.assertIn(("reuse", "training-1/lift-box"), self.db.history())
        self.assertEqual(self.table.state["pens"], DEMO["layout"])

    async def test_park_obstructed(self):
        self.table.state["park_clear"] = False
        await self.send("arrange")
        self.assertFalse(self.table.moves)
        self.assertIsNone(self.db.get("skill"))

    async def test_reject_moved_base(self):
        self.table.state["base"][0] += 15
        await self.send("arrange")
        self.assertFalse(self.table.moves)
        self.assertIsNone(self.db.get("skill"))

    async def test_no_box_proof(self):
        self.table.state["hidden"] = {}
        await self.send("arrange")
        self.assertTrue(self.bot.latched)
        self.assertIsNone(self.db.get("skill"))

    async def test_external_supply(self):
        self.table.state["pens"]["black"] = [200, 80, 90]
        self.table.state["hidden"] = {}
        await self.send("arrange")
        self.assertEqual(self.table.state["pens"], DEMO["layout"])
        self.assertNotIn("grasp handle", self.table.moves)

    async def test_recover_delivery(self):
        await self.send("get blue")
        await self.restart()
        await self.send("get red")
        self.assertEqual(self.db.get("out"), "red")
        self.assertEqual(self.table.state["pens"]["blue"], [0, 60, 0])

    async def test_delivered_pen_removed(self):
        await self.send("get blue")
        self.table.state["pens"].pop("blue")
        await self.send("get red")
        self.assertIn("Cannot verify", self.bot.message)
        self.assertNotIn("approach red", self.table.moves)

    async def test_teach(self):
        await self.send("arrange")
        self.table.state["pens"].update(blue=[0, 60, 0], red=[0, 0, 0])
        await self.send("teach")
        await self.restart()
        await self.send("arrange")
        self.assertEqual(self.table.state["pens"]["blue"], [0, 60, 0])

    async def test_stop_in_flight(self):
        self.bot.submit("get blue")
        async with asyncio.timeout(1):
            while not self.table.state["held"]:
                await asyncio.sleep(0)
        await self.send("stop")
        self.assertTrue(self.bot.latched)
        self.assertIsNotNone(self.db.get("pending"))
        await self.restart()
        await self.send("get red")
        self.assertFalse(self.table.moves)
        self.table.state.update(held=None, box="open", pens=dict(DEMO["layout"]))
        await self.send("reconcile")
        await self.send("reset")
        self.assertFalse(self.bot.latched)
        await self.send("get red")
        self.assertEqual(self.db.get("out"), "red")

    async def test_correction_before_grasp(self):
        self.bot.submit("get blue")
        async with asyncio.timeout(1):
            while not self.table.moves:
                await asyncio.sleep(0)
        await self.send("red instead")
        self.assertNotIn("lift blue", self.table.moves)
        self.assertEqual(self.db.get("out"), "red")

    async def test_correction_at_destination(self):
        self.bot.submit("get blue")
        async with asyncio.timeout(1):
            while "lower blue" not in self.table.moves:
                await asyncio.sleep(0)
        await self.send("red instead")
        self.assertNotIn(("verified", "blue [0, 240, 0]"), self.db.history())
        self.assertEqual(self.db.get("out"), "red")

    async def test_stale_scene(self):
        scan = self.table.scan

        async def stale(held):
            return dict(await scan(held), captured=0)

        self.table.scan = stale
        await self.send("get blue")
        self.assertIn("Stale", self.bot.message)
        self.assertFalse(self.table.moves)

    async def test_all_six_pen_permutations(self):
        from itertools import permutations

        for slots in permutations(DEMO["layout"].values()):
            self.table.state.update(box="open", pens=dict(zip(DEMO["layout"], slots)))
            await self.send("arrange")
            self.assertEqual(self.table.state["pens"], DEMO["layout"])
            self.assertEqual(self.bot.message, "Verified reference layout.")

    async def test_station_preview_race(self):
        from unittest.mock import AsyncMock

        self.table.real = True

        async def shifted(*args):
            self.table.state["pens"]["blue"][0] += 12

        self.table.preflight = AsyncMock(side_effect=shifted)
        await self.send("get blue")
        self.assertTrue(self.bot.latched)
        self.assertNotIn("approach blue", self.table.moves)

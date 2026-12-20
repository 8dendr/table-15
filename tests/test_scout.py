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
        self.table = Table(self.db, .001)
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
        self.assertLess(self.table.moves.index("withdraw blue"), self.table.moves.index("approach red"))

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

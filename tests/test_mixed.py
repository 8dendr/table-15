"""System tests for the mixed-object path with no camera, robot or API."""

import asyncio
import copy
import unittest
from unittest.mock import AsyncMock

from scout.controller import Scout
from scout.mock import MixedTable, mixed_config
from scout.store import Memory


class Mixed(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db = Memory(":memory:")
        self.cfg = mixed_config()
        self.events = []
        self.start()

    def start(self):
        self.table = MixedTable(self.db, 0.005)
        self.bot = Scout(self.table, self.db, self.cfg, self.events.append)
        self.worker = asyncio.create_task(self.bot.run())

    async def shutdown(self):
        self.worker.cancel()
        await asyncio.gather(self.worker, return_exceptions=True)

    async def asyncTearDown(self):
        await self.shutdown()
        self.db.close()

    async def send(self, text):
        self.bot.submit(text)
        await asyncio.wait_for(self.bot.idle.wait(), 2)

    async def test_landmark_and_change(self):
        self.bot.submit("get the one beside the blue pen")
        async with asyncio.timeout(1):
            while not self.table.state["held"]:
                await asyncio.sleep(0.001)
        await self.send("get the sponge")
        self.assertLess(
            self.table.moves.index("withdraw @eraser"), self.table.moves.index("approach @sponge")
        )
        self.assertEqual(self.table.state["pens"]["@eraser"], [160, 0, 0])
        self.assertEqual(self.db.get("out"), "@sponge")
        await self.shutdown()
        self.start()
        self.assertFalse(self.table.moves)
        await self.send("return")
        self.assertEqual(self.table.state["pens"]["@sponge"], [160, 80, 0])

    async def test_rejected_item(self):
        self.table.state["pens"]["@mug"] = [300, 100, 0]
        await self.send("get the mug")
        self.assertIn("No unique approved grasp", self.bot.message)
        self.assertFalse(self.table.moves)

    async def test_duplicate(self):
        original = self.table.scan

        async def duplicate(held):
            scene = await original(held)
            same = copy.deepcopy(scene["candidates"][0])
            same.update(id="C3", pose=[200, 200, 0])
            scene["candidates"].append(same)
            return scene

        self.table.scan = duplicate
        await self.send("find the eraser")
        self.assertIn("No unique approved grasp", self.bot.message)
        self.assertFalse(self.table.moves)

    async def test_unsupported_geometry(self):
        self.cfg["profiles"]["eraser"]["width_mm"] = [2, 8]
        await self.send("get eraser")
        self.assertIn("No unique approved grasp", self.bot.message)
        self.assertFalse(self.table.moves)

    async def test_raced_vision(self):
        async def shifted(query, scene):
            self.table.state["pens"]["@eraser"] = [167, 0, 0]
            return {"id": "C1", "label": "eraser"}

        self.table.identify = shifted
        await self.send("get eraser")
        self.assertIn("Scene changed", self.bot.message)
        self.assertFalse(self.table.moves)

    async def test_correction_before_identification(self):
        started = asyncio.Event()

        async def blocked(query, scene):
            started.set()
            await asyncio.sleep(40)

        self.table.identify = blocked
        self.bot.submit("get eraser")
        await asyncio.wait_for(started.wait(), 1)
        await self.send("get red")
        self.assertEqual(self.db.get("out"), "red")
        self.assertNotIn("approach @eraser", self.table.moves)

    async def test_blocked_return(self):
        await self.send("get eraser")
        self.table.state["unknown"] = [[160, 0, 10]]
        await self.send("get blue")
        self.assertIn("Blocked", self.bot.message)
        self.assertNotIn("approach blue", self.table.moves)

    async def test_identity_changed(self):
        await self.send("get eraser")
        old = self.table.item
        self.table.item = lambda k, p: old("@mug" if k == "@eraser" else k, p)
        await self.send("get red")
        self.assertIn("Cannot verify", self.bot.message)
        self.assertNotIn("approach red", self.table.moves)

    async def test_approve_on_fresh_scan_only(self):
        self.bot.armed = False
        self.table.real = True
        self.table.pen_zone = lambda pose: None
        self.bot.objects.registry.clear()
        await self.send("approve C1 eraser")
        self.assertIn("Use scan", self.bot.message)
        await self.send("scan")
        await self.send("approve C1 eraser")
        self.assertIn("@eraser", self.db.get("objects"))
        self.assertFalse(self.table.moves)

    async def test_read_only_identity(self):
        await self.send("identify the eraser")
        self.assertIn("Identified eraser", self.bot.message)
        self.assertFalse(self.table.moves)

    async def test_no_image_sharing(self):
        self.table.real = True
        self.table.share_images = False
        self.table.identify = AsyncMock()
        await self.send("identify the eraser")
        self.assertIn("sharing is disabled", self.bot.message)
        self.table.identify.assert_not_awaited()
        self.assertFalse(self.table.moves)

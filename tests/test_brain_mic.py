"""Exercise timed microphone sessions through the loopback API with a fake listener."""

import asyncio
import json
import unittest
from unittest.mock import patch

from scout.brain.__main__ import Dashboard
from scout.brain.lab import Lab
from scout.brain.microphone import Microphone
from scout.brain.sync import Sync

OFF = {"active": False, "seconds": 0}


class MicrophoneTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        store = Sync(":memory:", "team", "desk")
        self.addCleanup(store.close)
        self.lab = Lab(store, delay=0)
        self.addAsyncCleanup(self.lab.close)
        self.api = Dashboard(self.lab, 8765)
        self.mic = Microphone(self.api)
        self.api.microphone = self.mic
        self.started = asyncio.Event()
        self.closed = asyncio.Event()

        async def fake_listen(command, message, *, generation, on_level=None):
            self.command = command
            self.generation = generation
            message("Listening")
            self.started.set()
            try:
                await asyncio.Future()
            finally:
                self.closed.set()

        self.listen = self.enterContext(
            patch("scout.brain.microphone.listen", side_effect=fake_listen)
        )
        self.addAsyncCleanup(self.mic.stop)

    async def request(self, action=None, text="", *, expected=200, origin=None):
        if action is None:
            line, body = "GET /api/state", b""
        else:
            line = "POST /api/control"
            body = json.dumps({"action": action, "text": text}).encode()
        headers = (
            f"{line} HTTP/1.1\r\nHost: {self.api.host}\r\n"
            f"Origin: {origin or 'http://' + self.api.host}\r\n"
            "X-Scout: 1\r\nContent-Type: application/json\r\n"
            f"Content-Length: {len(body)}\r\n\r\n"
        )
        stream = asyncio.StreamReader()
        stream.feed_data(headers.encode() + body)
        stream.feed_eof()
        status, mime, state = await self.api.route(stream)
        self.assertEqual(status, expected, state)
        self.assertEqual(mime, "application/json")
        return state

    async def start(self):
        self.started.clear()
        self.closed.clear()
        state = await self.request("mic-start")
        self.assertTrue(state["microphone"]["active"])
        await asyncio.wait_for(self.started.wait(), 1)

    async def test_requires_local_opt_in(self):
        self.assertEqual((await self.request())["microphone"], OFF)
        await self.request("mic-start", expected=403, origin="https://example.invalid")
        self.api.microphone = None
        await self.request("mic-start", expected=400)
        self.listen.assert_not_called()

    async def test_start_duplicate_stop_and_restart(self):
        await self.start()
        state = await self.request()
        self.assertEqual(state["voice"], "Listening")
        self.assertTrue(0 < state["microphone"]["seconds"] <= 30)
        await self.request("mic-start", expected=400)
        self.listen.assert_awaited_once()
        version = self.generation()
        await self.request("say", "Call blue ocean")
        self.assertGreater(self.generation(), version)
        state = await self.request("mic-stop")
        self.assertTrue(self.closed.is_set())
        self.assertEqual(state["microphone"], OFF)
        self.assertFalse(state["stopped"])
        self.assertEqual((await self.request("mic-stop"))["microphone"], OFF)
        await self.start()
        self.assertEqual(self.listen.await_count, 2)

    async def test_timeout_cancels_listener_without_stopping_table(self):
        with patch("scout.brain.microphone.SECONDS", 0.02):
            await self.start()
            await asyncio.wait_for(self.mic.task, 1)
        self.assertTrue(self.closed.is_set())
        state = await self.request()
        self.assertEqual(state["microphone"], OFF)
        self.assertIn("Time is up", state["voice"])
        self.assertFalse(state["stopped"])
        await self.start()

    async def test_dashboard_stop_closes_listener(self):
        await self.start()
        state = await self.request("stop")
        self.assertTrue(self.closed.is_set())
        self.assertTrue(state["stopped"])
        self.assertEqual(state["microphone"], OFF)

    async def test_typed_stop_closes_listener(self):
        await self.start()
        state = await self.request("say", "STOP!")
        self.assertTrue(self.closed.is_set())
        self.assertTrue(state["stopped"])
        self.assertEqual(state["microphone"], OFF)

    async def test_spoken_stop_closes_listener(self):
        await self.start()
        self.command("please stop")
        await asyncio.wait_for(self.closed.wait(), 1)
        state = await self.request()
        self.assertTrue(state["stopped"])
        self.assertEqual(state["microphone"], OFF)
        self.assertEqual(self.lab.table.moves, [])

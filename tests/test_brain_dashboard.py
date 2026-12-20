"""Loopback API tests with an in-memory request stream. No sockets or credentials."""

import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from scout.brain.__main__ import Dashboard, settings
from scout.brain.lab import Lab
from scout.brain.sync import Sync


class LocalSettings(unittest.TestCase):
    def test_disable_cloud_and_keep_origins_paired(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {}, clear=True):
            path = Path(folder) / ".env.brain"
            path.write_text(
                "SUPABASE_SECRET_KEY=sb_secret_test\nSUPABASE_URL=https://example.test\nSCOUT_NODE=desk\n"
            )
            self.assertEqual(settings(True, path)["key"], "")
            self.assertEqual(settings(False, path)["node"], "desk")
            os.environ["SUPABASE_URL"] = "https://other.test"
            self.assertFalse(settings(False, path)["key"])
            os.environ["SUPABASE_SECRET_KEY"] = "sb_secret_new"
            self.assertEqual(settings(False, path)["key"], "sb_secret_new")
            self.assertFalse(settings(True, path)["url"])


class DashboardTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.store = Sync(":memory:", "team", "desk", "https://example.test", "sb_secret_test")
        self.lab = Lab(self.store, delay=0)
        self.api = Dashboard(self.lab, 8765)
        self.addCleanup(self.store.close)
        self.addAsyncCleanup(self.lab.close)

    async def route(
        self, path="/api/control", data=None, host="127.0.0.1:8765", extra="", header=True
    ):
        method = "GET" if data is None else "POST"
        body = b"" if data is None else json.dumps(data).encode()
        raw = f"{method} {path} HTTP/1.1\r\nHost: {host}\r\n{extra}"
        if header:
            raw += "X-Scout: 1\r\nContent-Type: application/json\r\n"
        raw += f"Content-Length: {len(body)}\r\n\r\n"
        stream = asyncio.StreamReader()
        stream.feed_data(raw.encode() + body)
        stream.feed_eof()
        return await self.api.route(stream)

    async def test_protect_local_actions_and_files(self):
        args = {"action": "say", "text": "arrange"}
        for opts in [
            {"host": "example.test"},
            {"extra": "Origin: https://example.test\r\n"},
            {"extra": "Sec-Fetch-Site: cross-site\r\n"},
            {"header": False},
        ]:
            code, _, _ = await self.route(data=args, **opts)
            self.assertEqual(code, 403)
        self.assertEqual((await self.route("/.env.brain"))[0], 404)
        self.assertEqual((await self.route("/../local/scout-pg.key"))[0], 404)
        self.assertEqual((await self.route(data={"action": "arm"}))[0], 400)
        self.assertEqual(self.lab.table.moves, [])
        for path in ("/", "/app.js", "/style.css", "/table.js", "/api/state"):
            code, _, response = await self.route(path)
            self.assertEqual(code, 200)
            self.assertNotIn("sb_secret_test", str(response))

    async def test_preview_is_read_only_and_never_records_chat(self):
        code, _, state = await self.route(
            data={"action": "teach", "text": "Call the blue pen ocean"}
        )
        self.assertEqual(code, 200)
        alias = state["cards"][0]
        for text, steps in [
            ("Get ocean", ["get blue"]),
            ("Forget ocean", []),
            ("arm", []),
            ("stop", []),
            ("Call red ruby", []),
            ("Run unknown", []),
        ]:
            code, _, data = await self.route("/api/plan", {"text": text})
            self.assertEqual(code, 200)
            self.assertEqual(data["steps"], steps)
            self.assertTrue(data["preview"])
            if steps:
                self.assertEqual(data["card_id"], alias["id"])
            self.assertNotIn("change", data)
        self.assertEqual(self.api.generation, 1)
        self.assertEqual(len(self.store.events()), 1)
        self.assertEqual(self.lab.snapshot(), {k: v for k, v in state.items() if k != "camera"})

    async def test_camera_opt_in_and_explicit_preview_only(self):
        self.assertEqual((await self.route("/api/camera", {}))[0], 400)
        self.api.camera = AsyncMock()
        self.api.camera.snapshot.return_value = b"jpeg"
        self.assertTrue((await self.route("/api/state"))[2]["camera"])
        self.api.camera.snapshot.assert_not_called()
        self.assertEqual(await self.route("/api/camera", {}), (200, "image/jpeg", b"jpeg"))
        self.assertFalse(self.store.events())

    async def test_voice_and_form_dispatch(self):
        self.api.voice_command("I use red for marking homework")
        self.assertEqual(self.lab.knowledge().cards()[0]["steps"], ["get red"])
        code, _, _ = await self.route(data={"action": "teach", "text": "get blue"})
        self.assertEqual(code, 400)
        self.assertFalse(self.lab.active)
        self.api.voice_command("I am marking homework")
        await self.lab.watcher
        self.assertEqual(self.lab.db.get("out"), "red")
        self.assertNotIn("I am marking homework", str(self.store.events()))

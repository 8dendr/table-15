"""Mock only the SDK boundary. Never opens a camera or a Cloud connection."""

import asyncio
import os
import sys
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from scout.brain.camera import MAX_BYTES, UNAVAILABLE, Camera

ROBOT = "12345678-1234-1234-1234-123456789abc"
JPEG = b"\xff\xd8mock binary data\xff\xd9"


class CameraTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        env = {
            "RUA_API_URL": "https://example.invalid/",
            "RUA_API_TOKEN": "secret",
            "RUA_ROBOT": ROBOT,
        }
        self.enterContext(patch.dict(os.environ, env))
        self.factory = MagicMock()
        self.client = self.factory.return_value.__aenter__.return_value
        self.frame = SimpleNamespace(captured_at_unix_ns=time.time_ns(), jpeg=JPEG)
        self.client.camera_jpeg = AsyncMock(return_value=self.frame)
        module = SimpleNamespace(RuaClient=self.factory)
        self.enterContext(patch.dict(sys.modules, hebbian_rua=module))
        self.camera = Camera(ROBOT, "bench_view")
        self.factory.assert_not_called()

    async def refused(self, camera):
        with self.assertRaises(ValueError) as result:
            await camera.snapshot()
        self.assertEqual(str(result.exception), UNAVAILABLE)

    async def test_read_only_and_cache(self):
        results = await asyncio.gather(self.camera.snapshot(), self.camera.snapshot())
        self.assertEqual(results, [JPEG, JPEG])
        self.factory.assert_called_once_with(
            "https://example.invalid/", robot=ROBOT, bearer_token="secret"
        )
        self.client.camera_jpeg.assert_awaited_once_with("bench_view", maximum_bytes=MAX_BYTES)
        self.assertEqual([c[0] for c in self.client.method_calls], ["camera_jpeg"])
        self.factory.return_value.__aexit__.assert_awaited_once()
        self.camera._expires = 0
        await self.refused(self.camera)  # identical timestamp after expiry
        self.frame.captured_at_unix_ns = time.time_ns()
        self.assertEqual(await self.camera.snapshot(), JPEG)

    async def test_bad_configuration_never_connects(self):
        for robot, name in [(ROBOT, "../secret"), ("alias", "top"), (ROBOT, "top;open")]:
            await self.refused(Camera(robot, name))
        for env in [
            {"RUA_API_TOKEN": ""},
            {"RUA_API_URL": "http://example.invalid/"},
            {"RUA_API_URL": "https://user:token@example.invalid/"},
            {"RUA_ROBOT": "other"},
        ]:
            with patch.dict(os.environ, env):
                await self.refused(self.camera)
        self.factory.assert_not_called()

    async def test_no_stale_or_unbounded_frames(self):
        for stamp in (None, time.time_ns() - 5_000_000_000, time.time_ns() + 5_000_000_000):
            self.frame.captured_at_unix_ns = stamp
            await self.refused(self.camera)
        self.frame.captured_at_unix_ns = time.time_ns()
        for data in (b"text", b"\xff\xd8partial", b"\xff\xd8" + b"x" * MAX_BYTES + b"\xff\xd9"):
            self.frame.jpeg = data
            await self.refused(self.camera)

    async def test_redact_sdk_errors(self):
        self.client.camera_jpeg.side_effect = RuntimeError("token=secret")
        await self.refused(self.camera)
        self.factory.return_value.__aexit__.assert_awaited_once()

    async def test_timeout(self):
        async def delayed(*args, **kwargs):
            await asyncio.sleep(60)

        self.client.camera_jpeg.side_effect = delayed
        with patch("scout.brain.camera.TIMEOUT_SECONDS", 0.01):
            await self.refused(self.camera)
        self.factory.return_value.__aexit__.assert_awaited_once()

"""Camera discovery against a fake RUA SDK. No Cloud or hardware access."""

import asyncio
import os
import sys
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from scout.brain.camera import MAX_BYTES, UNAVAILABLE
from scout.brain.feeds import CameraFeeds

ROBOT = "12345678-1234-1234-1234-123456789abc"
JPEG = b"\xff\xd8test\xff\xd9"


class FeedsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        env = {
            "RUA_API_URL": "https://example.invalid",
            "RUA_API_TOKEN": "test-token",
            "RUA_ROBOT": ROBOT,
        }
        self.enterContext(patch.dict(os.environ, env))
        self.factory = MagicMock()
        self.client = self.factory.return_value.__aenter__.return_value
        self.client.camera_names = AsyncMock(return_value=["top", "overhead", "top", "Arm_WRIST"])
        frame = SimpleNamespace(captured_at_unix_ns=time.time_ns(), jpeg=JPEG)
        self.client.camera_jpeg = AsyncMock(return_value=frame)
        self.enterContext(
            patch.dict(sys.modules, hebbian_rua=SimpleNamespace(RuaClient=self.factory))
        )
        self.feeds = CameraFeeds(ROBOT)
        self.factory.assert_not_called()

    async def refused(self, request):
        with self.assertRaises(ValueError) as result:
            await request
        self.assertEqual(str(result.exception), UNAVAILABLE)

    async def test_discovery_scope_order_and_read_only_snapshots(self):
        first, second = await asyncio.gather(self.feeds.discover(), self.feeds.discover())
        self.assertEqual(first, ["overhead", "top"])
        first.append("injected")
        self.assertEqual(second, ["overhead", "top"])
        self.factory.assert_called_once_with(
            "https://example.invalid", robot=ROBOT, bearer_token="test-token"
        )
        self.client.camera_names.assert_awaited_once_with()
        for name in ("", "injected", "Arm_WRIST", "../camera", None):
            await self.refused(self.feeds.snapshot(name))
        self.client.camera_jpeg.assert_not_awaited()
        results = await asyncio.gather(self.feeds.snapshot("top"), self.feeds.snapshot("top"))
        self.assertEqual(results, [JPEG, JPEG])
        self.client.camera_jpeg.assert_awaited_once_with("top", maximum_bytes=MAX_BYTES)
        self.assertEqual([c[0] for c in self.client.method_calls], ["camera_names", "camera_jpeg"])
        self.assertEqual(self.factory.return_value.__aexit__.await_count, 2)

    async def test_single_camera_selection_and_expired_discovery(self):
        self.client.camera_names.return_value = ["wrist", "top"]
        self.assertEqual(await self.feeds.snapshot(""), JPEG)
        self.feeds._expires = 0
        self.client.camera_names.return_value = ["wrist"]
        self.assertEqual(await self.feeds.discover(), [])
        await self.refused(self.feeds.snapshot("top"))
        await self.refused(self.feeds.snapshot(""))
        self.client.camera_jpeg.assert_awaited_once()

    async def test_explicit_allowlist_bypasses_discovery(self):
        names = ["wrist"]
        feeds = CameraFeeds(ROBOT, names)
        names.append("extra")
        self.assertEqual(await feeds.discover(), ["wrist"])
        await self.refused(feeds.snapshot("extra"))
        await self.refused(CameraFeeds(ROBOT, []).snapshot("wrist"))
        self.assertEqual(await feeds.snapshot(""), JPEG)
        self.client.camera_names.assert_not_awaited()
        self.client.camera_jpeg.assert_awaited_once_with("wrist", maximum_bytes=MAX_BYTES)
        with self.assertRaises(ValueError):
            CameraFeeds(ROBOT, ["--arm"])

    async def test_cloud_checks_and_token_change(self):
        for env in (
            {"RUA_ROBOT": "other"},
            {"RUA_API_TOKEN": ""},
            {"RUA_API_URL": "http://example.invalid"},
            {"RUA_API_URL": "https://user@example.invalid"},
            {"RUA_API_URL": "https://example.invalid/path"},
        ):
            with patch.dict(os.environ, env):
                await self.refused(self.feeds.discover())
        await self.refused(CameraFeeds("invalid").discover())
        self.factory.assert_not_called()
        self.assertEqual(await self.feeds.snapshot("top"), JPEG)
        with patch.dict(os.environ, RUA_API_TOKEN="renewed"):
            self.client.camera_names.return_value = ["overhead"]
            await self.refused(self.feeds.snapshot("top"))
            self.factory.assert_called_with(
                "https://example.invalid", robot=ROBOT, bearer_token="renewed"
            )
        self.client.camera_jpeg.assert_awaited_once()

    async def test_failed_refresh_never_returns_stale_data(self):
        await self.feeds.discover()
        self.feeds._expires = 0
        self.client.camera_names.side_effect = RuntimeError("token=test-token")
        await self.refused(self.feeds.discover())
        await self.refused(self.feeds.snapshot("top"))
        self.client.camera_names.side_effect = None
        self.client.camera_names.return_value = ["top", "../unknown"]
        await self.refused(self.feeds.discover())
        self.client.camera_jpeg.assert_not_awaited()

    async def test_timeout(self):
        async def slow():
            await asyncio.sleep(60)

        self.client.camera_names.side_effect = slow
        with patch("scout.brain.feeds.TIMEOUT_SECONDS", 0.01):
            await self.refused(self.feeds.discover())
        self.factory.return_value.__aexit__.assert_awaited_once()

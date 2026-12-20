"""Optional read-only RUA camera preview. No control session, disk or shared memory."""

import asyncio
import os
import re
import time
from urllib.parse import urlsplit
from uuid import UUID

MAX_BYTES = 2 * 1024 * 1024
CACHE_SECONDS = 2
TIMEOUT_SECONDS = 4
UNAVAILABLE = (
    "Camera unavailable. Check the assigned robot, camera, Cloud login and feed freshness."
)


class Camera:
    def __init__(self, robot: str, name: str):
        self.robot = robot
        self.name = name
        self._lock = asyncio.Lock()
        self._cached = None
        self._expires = 0.0
        self._last_stamp = 0

    async def snapshot(self) -> bytes:
        """Read one JPEG. Concurrent requests on the dashboard loop share a two-second cache."""
        try:
            async with asyncio.timeout(TIMEOUT_SECONDS), self._lock:
                if self._cached and time.monotonic() < self._expires:
                    return self._cached
                self._cached = None
                origin = os.environ.get("RUA_API_URL", "").strip()
                token = os.environ.get("RUA_API_TOKEN", "").strip()
                selected = os.environ.get("RUA_ROBOT", "").strip()
                url = urlsplit(origin)
                if (
                    url.scheme != "https"
                    or not url.hostname
                    or url.username is not None
                    or url.path not in ("", "/")
                    or url.query
                    or url.fragment
                    or not token
                    or str(UUID(self.robot)) != self.robot
                    or (selected and selected != self.robot)
                    or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}", self.name)
                ):
                    raise ValueError(UNAVAILABLE)

                from hebbian_rua import RuaClient

                async with RuaClient(origin, robot=self.robot, bearer_token=token) as client:
                    frame = await client.camera_jpeg(self.name, maximum_bytes=MAX_BYTES)
                stamp = int(frame.captured_at_unix_ns)
                age = (time.time_ns() - stamp) / 1e9
                image = frame.jpeg
                if (
                    stamp <= self._last_stamp
                    or not -0.1 <= age <= 1.5
                    or not isinstance(image, bytes)
                    or not 4 < len(image) <= MAX_BYTES
                    or not image.startswith(b"\xff\xd8")
                    or not image.endswith(b"\xff\xd9")
                ):
                    raise ValueError(UNAVAILABLE)
                self._last_stamp = stamp
                self._cached = image
                self._expires = time.monotonic() + min(CACHE_SECONDS, 1.5 - age)
                return image
        except Exception:  # noqa: BLE001 - never expose SDK, credential or transport details
            raise ValueError(UNAVAILABLE) from None

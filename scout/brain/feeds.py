"""Read-only camera selection for one assigned RUA Cloud robot."""

import asyncio
import os
import re
import time
from urllib.parse import urlsplit
from uuid import UUID

from .camera import TIMEOUT_SECONDS, UNAVAILABLE, Camera

DISCOVERY_SECONDS = 5
_NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}")


def _ordered(names: list[str]) -> list[str]:
    if not isinstance(names, list) or any(
        not isinstance(name, str) or not _NAME.fullmatch(name) for name in names
    ):
        raise ValueError(UNAVAILABLE)
    return sorted(dict.fromkeys(names), key=lambda name: name.lower() != "overhead")


def _cloud(robot: str) -> tuple[str, str]:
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
        or str(UUID(robot)) != robot
        or (selected and selected != robot)
    ):
        raise ValueError(UNAVAILABLE)
    return origin, token


class CameraFeeds:
    """Use an explicit allowlist, or discover non-wrist cameras on demand."""

    def __init__(self, robot: str, names: list[str] | None = None):
        self._robot = robot
        self._fixed = _ordered(names) if names is not None else None
        self._lock = asyncio.Lock()
        self._expires = 0.0
        self._source = None
        self._cameras: dict[str, Camera] = {}

    async def _available(self) -> dict[str, Camera]:
        try:
            async with asyncio.timeout(TIMEOUT_SECONDS), self._lock:
                origin, token = _cloud(self._robot)
                # A login or endpoint change invalidates both caches.
                source = hash((origin, token))
                if self._source == source and (
                    self._fixed is not None or time.monotonic() < self._expires
                ):
                    return self._cameras

                self._expires = 0.0
                previous = self._cameras if self._source == source else {}
                names = self._fixed
                if names is None:
                    from hebbian_rua import RuaClient

                    async with RuaClient(origin, robot=self._robot, bearer_token=token) as client:
                        reported = _ordered(await client.camera_names())
                    names = [name for name in reported if "wrist" not in name.lower()]
                # Preserve Camera's last accepted timestamp for continuing feeds.
                self._cameras = {
                    name: previous.get(name) or Camera(self._robot, name) for name in names
                }
                self._source = source
                self._expires = time.monotonic() + DISCOVERY_SECONDS
                return self._cameras
        except Exception:  # noqa: BLE001 - redact transport and SDK errors
            raise ValueError(UNAVAILABLE) from None

    async def discover(self) -> list[str]:
        if self._fixed is not None:
            return self._fixed.copy()
        return list(await self._available())

    async def snapshot(self, name: str) -> bytes:
        cameras = await self._available()
        if name == "" and len(cameras) == 1:
            name = next(iter(cameras))
        if not isinstance(name, str) or name not in cameras:
            raise ValueError(UNAVAILABLE)
        return await cameras[name].snapshot()

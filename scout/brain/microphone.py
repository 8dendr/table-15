"""Explicitly enabled, time-limited microphone sessions for the local simulator."""

import asyncio
import math
import time

from .audio import listen

SECONDS = 30


class Microphone:
    def __init__(self, dashboard):
        self.dashboard = dashboard
        self.task = None
        self.deadline = 0
        self.level = 0.0

    def status(self):
        active = self.task is not None and not self.task.done()
        return {
            "active": active,
            "seconds": max(0, math.ceil(self.deadline - time.monotonic())) if active else 0,
        }

    def _level(self, value):
        self.level = max(value, self.level * 0.96)

    def _message(self, text):
        self.dashboard.lab.voice = text

    def start(self):
        if self.status()["active"]:
            raise ValueError("Microphone already running.")
        self.level = 0.0
        self._message("Connecting microphone")
        self.deadline = time.monotonic() + SECONDS
        self.task = asyncio.create_task(self._session())

    async def _session(self):
        try:
            async with asyncio.timeout(SECONDS):
                await listen(
                    self.dashboard.voice_command,
                    self._message,
                    generation=lambda: self.dashboard.generation,
                    on_level=self._level,
                )
        except TimeoutError:
            self._message("Time is up. Mic off.")

    async def stop(self):
        if self.task and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
        self._message("Mic off.")

"""Short browser microphone sessions. PCM and API credentials stay out of storage."""

import asyncio
import math
import os
import secrets
import time
from collections import deque

from .audio import LISTENING, Speech, _ready, _transcribe

SECONDS = 30
IDLE = 4
FRAME = 960


class BrowserMic:
    def __init__(self, dashboard):
        self.dashboard = dashboard
        self.task = None
        self._id = None
        self.deadline = 0

    def status(self):
        active = self._id is not None
        seconds = max(0, math.ceil(self.deadline - time.monotonic())) if active else 0
        return {"active": active, "seconds": seconds}

    async def start(self):
        if self._id is not None:
            raise ValueError("Microphone already running.")
        if not os.environ.get("OPENAI_API_KEY", "").strip():
            raise ValueError("Set OPENAI_API_KEY on the server or use text.")
        try:
            threshold = int(os.getenv("SCOUT_MIC_RMS", "500"))
            if not 1 <= threshold <= 32767:
                raise ValueError
        except ValueError:
            raise ValueError("Check the microphone threshold.") from None
        self.speech = Speech(threshold)
        # Explicit fallback for noisy rooms. Never resend an automatically committed phrase.
        self.recent = deque(maxlen=6 * 50)
        self.recent_version = self.dashboard.generation
        self.turns = asyncio.Queue(maxsize=1)
        self.last_packet = time.monotonic()
        self.deadline = self.last_packet + SECONDS
        self.frames = 0
        self._id = secrets.token_urlsafe(24)
        self.dashboard.lab.voice = "Connecting microphone"
        self.task = asyncio.create_task(self._run())
        return self._id

    def _check(self, token):
        if (
            not self._id
            or not isinstance(token, str)
            or not token.isascii()
            or not secrets.compare_digest(token, self._id)
        ):
            raise ValueError("Microphone session expired.")

    async def feed(self, session_id, pcm_bytes):
        self._check(session_id)
        now = time.monotonic()
        if now >= self.deadline or now - self.last_packet > IDLE:
            await self.stop(session_id)
            raise ValueError("Microphone session expired.")
        if (
            not isinstance(pcm_bytes, bytes)
            or not 0 < len(pcm_bytes) <= 25 * FRAME
            or len(pcm_bytes) % FRAME
            or self.frames + len(pcm_bytes) // FRAME > SECONDS * 50
        ):
            await self.stop(session_id)
            raise ValueError("Invalid or interrupted audio. Start a new session.")
        self.frames += len(pcm_bytes) // FRAME
        self.last_packet = now
        for pos in range(0, len(pcm_bytes), FRAME):
            if self.recent_version != self.dashboard.generation:
                self.recent.clear()
                self.recent_version = self.dashboard.generation
            frame = pcm_bytes[pos : pos + FRAME]
            self.recent.append(frame)
            turn = self.speech.add(frame)
            if self.speech.loud == 1:
                self.generation = self.dashboard.generation
            if turn:
                self.recent.clear()
                if self.turns.full():
                    self.turns.get_nowait()
                self.turns.put_nowait((self.speech.epoch, self.generation, turn))

    def submit(self, session_id):
        """Commit an explicit boundary without waiting for a quiet gap."""
        self._check(session_id)
        if (
            len(self.recent) < 10
            or self.recent_version != self.dashboard.generation
            or self.turns.full()
            or self.dashboard.lab.voice == "Transcribing"
        ):
            raise ValueError("Wait for Listening, then speak a short phrase.")
        pcm = b"".join(self.recent)
        if max(map(abs, memoryview(pcm).cast("h"))) < 50:
            raise ValueError("No microphone signal detected.")
        self.recent.clear()
        self.dashboard.generation += 1
        self.speech = Speech(self.speech.threshold)
        self.turns.put_nowait((None, self.dashboard.generation, pcm))
        self.dashboard.lab.voice = "Transcribing"

    def _current(self, epoch, version):
        now = time.monotonic()
        return (
            self._id is not None
            and now < self.deadline
            and now - self.last_packet < IDLE
            and (epoch is None or self.speech.epoch == epoch)
            and self.dashboard.generation == version
        )

    async def _stream(self):
        from openai import AsyncOpenAI

        async with (
            AsyncOpenAI(max_retries=0) as client,
            client.realtime.connect(
                extra_query={"intent": "transcription"}, max_retries=0
            ) as connection,
        ):
            await _ready(connection)
            while True:
                self.dashboard.lab.voice = LISTENING
                epoch, version, pcm = await self.turns.get()
                if self._current(epoch, version):
                    self.dashboard.lab.voice = "Transcribing"
                    text = await _transcribe(connection, pcm)
                    if text and self._current(epoch, version):
                        self.dashboard.voice_command(text)
                    elif not text and self._current(epoch, version):
                        self.dashboard.lab.say("I couldn’t hear a clear phrase. Please try again.")
                del pcm

    async def _run(self):
        stream = asyncio.create_task(self._stream())
        message = "Mic off."
        try:
            while True:
                remaining = min(self.deadline, self.last_packet + IDLE) - time.monotonic()
                if remaining <= 0:
                    message = (
                        "Time is up. Mic off."
                        if time.monotonic() >= self.deadline
                        else "Audio interrupted. Mic off."
                    )
                    break
                done, _ = await asyncio.wait([stream], timeout=remaining)
                if done:
                    await stream
                    break
        except Exception:  # Avoid displaying transport errors or vendor data.
            message = "Voice offline. Check model access and the network."
        finally:
            stream.cancel()
            await asyncio.gather(stream, return_exceptions=True)
            self._clear(message)

    def _clear(self, message):
        self._id = self.speech = self.turns = self.recent = None
        self.dashboard.lab.voice = message

    async def stop(self, session_id=None):
        if session_id is not None:
            self._check(session_id)
        if self._id is None:
            return
        task = self.task
        self.deadline = 0
        if not task.cancelling():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        if self.task is task and self._id is not None:
            self._clear("Mic off.")

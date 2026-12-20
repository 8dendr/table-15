"""Synthetic browser PCM, in-memory fake Realtime connection and no devices."""

import asyncio
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from scout.brain.browser_audio import BrowserMic

LOUD = (2000).to_bytes(2, "little") * 480
QUIET = bytes(960)


class BrowserAudioTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.enterContext(patch.dict(os.environ, OPENAI_API_KEY="mock", SCOUT_MIC_RMS="500"))
        api = Mock()
        api.AsyncOpenAI.return_value = AsyncMock()
        api.AsyncOpenAI.return_value.__aenter__.return_value.realtime = Mock()
        api.AsyncOpenAI.return_value.__aenter__.return_value.realtime.connect.return_value = (
            AsyncMock()
        )
        self.enterContext(patch.dict(sys.modules, openai=api))
        self.enterContext(patch("scout.brain.browser_audio._ready", new=AsyncMock()))
        self.transcribe = self.enterContext(
            patch("scout.brain.browser_audio._transcribe", new=AsyncMock(return_value="get blue"))
        )
        self.dash = SimpleNamespace(
            generation=1, lab=SimpleNamespace(voice=None), voice_command=Mock()
        )
        self.mic = BrowserMic(self.dash)
        self.addAsyncCleanup(self.mic.stop)
        self.token = await self.mic.start()

    async def phrase(self):
        await self.mic.feed(self.token, LOUD * 10 + QUIET * 10)
        await self.mic.feed(self.token, QUIET * 22)

    async def test_speech_and_explicit_stop(self):
        done = asyncio.Event()
        self.dash.voice_command.side_effect = lambda _: done.set()
        await self.phrase()
        await asyncio.wait_for(done.wait(), 1)
        self.dash.voice_command.assert_called_once_with("get blue")
        self.assertLessEqual(self.mic.status()["seconds"], 30)
        await self.mic.stop(self.token)
        self.assertEqual(self.mic.status(), dict(active=False, seconds=0))
        with self.assertRaises(ValueError):
            await self.mic.feed(self.token, QUIET)
        self.assertNotEqual(self.token, await self.mic.start())

    async def test_invalid_session_and_invalid_audio(self):
        with self.assertRaises(ValueError):
            await self.mic.start()
        for bad in [None, "wrong", "✕", 42]:
            with self.assertRaises(ValueError):
                await self.mic.feed(bad, LOUD)
        with self.assertRaises(ValueError):
            await self.mic.stop("wrong")
        self.assertTrue(self.mic.status()["active"])
        with self.assertRaises(ValueError):
            await self.mic.feed(self.token, LOUD * 26)
        self.assertFalse(self.mic.status()["active"])
        self.transcribe.assert_not_awaited()

    async def test_late_final_after_typed_input(self):
        began, release, finished = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def delayed(*_):
            began.set()
            await release.wait()
            finished.set()
            return "get blue"

        self.transcribe.side_effect = delayed
        await self.phrase()
        await asyncio.wait_for(began.wait(), 1)
        self.dash.generation += 1
        release.set()
        await asyncio.wait_for(finished.wait(), 1)
        self.dash.voice_command.assert_not_called()

    async def test_new_speech_replaces_earlier_turn(self):
        await self.phrase()
        await self.phrase()
        done = asyncio.Event()
        self.dash.voice_command.side_effect = lambda _: done.set()
        await asyncio.wait_for(done.wait(), 1)
        self.transcribe.assert_awaited_once()

    async def test_network_failure_redacted(self):
        self.transcribe.side_effect = RuntimeError("private failure")
        await self.phrase()
        await asyncio.wait_for(self.mic.task, 1)
        self.assertFalse(self.mic.status()["active"])
        self.assertNotIn("private", self.dash.lab.voice)
        self.dash.voice_command.assert_not_called()

    async def test_disconnect_expires(self):
        await self.mic.stop()
        with patch("scout.brain.browser_audio.IDLE", 0.01):
            await self.mic.start()
            await asyncio.wait_for(self.mic.task, 1)
        self.assertFalse(self.mic.status()["active"])
        self.dash.voice_command.assert_not_called()

    async def test_missing_credentials(self):
        await self.mic.stop()
        with patch.dict(os.environ, OPENAI_API_KEY=""):
            with self.assertRaises(ValueError):
                await self.mic.start()

    async def test_send_phrase_skips_quiet_gap_and_cannot_replay(self):
        done = asyncio.Event()
        self.dash.voice_command.side_effect = lambda _: done.set()
        await self.mic.feed(self.token, LOUD * 24)
        self.transcribe.assert_not_awaited()
        self.mic.submit(self.token)
        await asyncio.wait_for(done.wait(), 1)
        self.dash.voice_command.assert_called_once_with("get blue")
        with self.assertRaises(ValueError):
            self.mic.submit(self.token)
        self.transcribe.assert_awaited_once()

    async def test_send_phrase_rejects_silence_and_stale_input(self):
        await self.mic.feed(self.token, QUIET * 24)
        with self.assertRaises(ValueError):
            self.mic.submit(self.token)
        await self.mic.feed(self.token, LOUD * 24)
        self.dash.generation += 1
        with self.assertRaises(ValueError):
            self.mic.submit(self.token)
        self.transcribe.assert_not_awaited()

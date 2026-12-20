"""Dashboard dictation tests. Synthetic PCM only, with no microphone or network."""

import asyncio
import base64
import importlib.util
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from scout.brain.audio import FINAL, Speech, _ready, _stream, _transcribe, listen

LOUD = (2000).to_bytes(2, "little") * 480
QUIET = bytes(960)
PHRASE = [LOUD] * 10 + [QUIET] * 32
READY = [{"type": "session.created"}, {"type": "session.updated"}]


def committed(item="a"):
    return {"type": "input_audio_buffer.committed", "item_id": item}


def final(text, item="a"):
    return {"type": FINAL, "content_index": 0, "item_id": item, "transcript": text}


def connection(*events):
    c = AsyncMock()
    c.recv_bytes.side_effect = [json.dumps(e).encode() for e in events]
    return c


class SpeechTests(unittest.TestCase):
    def test_skips_noise_and_clipped_phrases(self):
        speech = Speech(500)
        for frame in [LOUD] * 5 + [QUIET] * 32 + [LOUD] * 750 + [QUIET] * 32:
            self.assertIsNone(speech.add(frame))
        self.assertEqual([speech.add(f) for f in PHRASE][-1], b"".join(PHRASE))
        with self.assertRaises(RuntimeError):
            speech.add(b"bad")


class DictationTests(unittest.IsolatedAsyncioTestCase):
    async def test_invalid_configuration_never_starts_microphone(self):
        for key, threshold in [("", "500"), ("test", "-1"), ("test", "no")]:
            statuses = []
            with patch.dict(os.environ, OPENAI_API_KEY=key, SCOUT_MIC_RMS=threshold):
                await listen(self.fail, statuses.append)
            self.assertTrue(statuses[-1].startswith("Voice off."))

    @unittest.skipUnless(importlib.util.find_spec("openai"), "optional OpenAI SDK")
    async def test_sdk_transcription_only(self):
        from openai.resources.realtime.realtime import AsyncRealtimeConnection

        socket = AsyncMock()
        events = [*READY, committed(), final("Get the blue pen.")]
        socket.recv.side_effect = [json.dumps(e).encode() for e in events]
        conn = AsyncRealtimeConnection(socket, max_retries=0)
        await _ready(conn)
        pcm = b"".join(PHRASE)
        self.assertEqual(await _transcribe(conn, pcm), "Get the blue pen.")
        sent = [json.loads(call.args[0]) for call in socket.send.await_args_list]
        self.assertEqual(sent[0]["type"], "session.update")
        session = sent[0]["session"]
        self.assertEqual(session["type"], "transcription")
        config = session["audio"]["input"]
        self.assertEqual(config["format"], {"type": "audio/pcm", "rate": 24000})
        self.assertIsNone(config["turn_detection"])
        self.assertEqual(config["transcription"]["model"], "gpt-live-transcribe")
        self.assertEqual(sent[-1], {"type": "input_audio_buffer.commit"})
        self.assertEqual(b"".join(base64.b64decode(m["audio"]) for m in sent[1:-1]), pcm)

    async def test_uses_matching_final_even_before_ack(self):
        delta = {"type": FINAL.replace("completed", "delta"), "item_id": "a", "delta": "Get"}
        c = connection(
            delta, final("Get blue", "old"), final(" The red one instead! "), committed()
        )
        self.assertEqual(await _transcribe(c, LOUD), "The red one instead!")

    async def test_rejects_failed_or_malformed_turns(self):
        failed = dict(final("Get red"), type=FINAL.replace("completed", "failed"))
        for event in [failed, final(""), final("get\nblue"), final(22), final("a" * 301)]:
            self.assertIsNone(await _transcribe(connection(committed(), event), LOUD))
        with self.assertRaisesRegex(RuntimeError, "^Voice stream unavailable$"):
            await _transcribe(connection({"type": "error", "message": "private key"}), LOUD)

    async def test_new_speech_supersedes_late_final_and_cancel_closes_mic(self):
        await self._check_correction(typed=False)

    async def test_typed_correction_supersedes_late_final(self):
        await self._check_correction(typed=True)

    async def _check_correction(self, typed):
        sd = MagicMock()
        requests = []
        version = 0
        start = asyncio.Event()
        finish = asyncio.Event()
        delivered = asyncio.Event()
        processed = asyncio.Event()
        loop = asyncio.get_running_loop()

        def status(message):
            if message == "Listening" and start.is_set():
                processed.set()

        def on_text(text):
            self.assertIs(asyncio.get_running_loop(), loop)
            requests.append(text)
            delivered.set()

        async def transcribe(conn, pcm):
            if not start.is_set():
                start.set()
                await finish.wait()
                return "Get blue"
            return "Red instead"

        async def feed():
            callback = sd.RawInputStream.call_args.kwargs["callback"]
            for frame in PHRASE:
                callback(frame, 480, None, SimpleNamespace(input_overflow=False))
                await asyncio.sleep(0.001)

        with patch("scout.brain.audio._transcribe", transcribe):
            stream = asyncio.create_task(
                _stream(connection(*READY), sd, on_text, status, 500, lambda: version)
            )
            try:
                await asyncio.sleep(0)
                await feed()
                await asyncio.wait_for(start.wait(), 1)
                if typed:
                    version += 1
                    finish.set()
                    await asyncio.wait_for(processed.wait(), 1)
                    self.assertEqual(requests, [])
                    await feed()
                else:
                    await feed()
                    finish.set()
                await asyncio.wait_for(delivered.wait(), 1)
            finally:
                stream.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await stream
        self.assertEqual(requests, ["Red instead"])
        sd.RawInputStream.return_value.__exit__.assert_called_once()

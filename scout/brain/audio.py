"""Optional dashboard dictation. No speaker, tools, motion or assistant generation."""

import asyncio
import base64
import json
import os
from collections import deque

from ..voice import FORMAT, RATE, Audio

MODEL = "gpt-live-transcribe"
LISTENING = "Listening"
FINAL = "conversation.item.input_audio_transcription.completed"


class Speech:
    """Split a single speaker's 20 ms PCM blocks at quiet gaps, locally."""

    def __init__(self, threshold):
        self.threshold = threshold
        self.preroll = deque(maxlen=12)
        self.active = []
        self.loud = 0
        self.quiet = 0
        self.epoch = 0
        self.discarding = False

    def add(self, frame):
        if len(frame) != RATE // 50 * 2:
            raise RuntimeError("Unexpected PCM size")
        samples = memoryview(frame).cast("h")
        loud = sum(s * s for s in samples) >= len(samples) * self.threshold**2
        self.quiet = 0 if loud else self.quiet + 1
        if self.discarding:
            if self.quiet >= 32:
                self.discarding = False
            return None
        if not self.active:
            self.preroll.append(frame)
            self.loud = self.loud + 1 if loud else 0
            if self.loud >= 3:
                self.epoch += 1
                self.active = list(self.preroll)
                self.preroll.clear()
            return None
        self.active.append(frame)
        self.loud += int(loud)
        if len(self.active) >= 600:
            # Never submit a clipped prefix or suffix as a separate instruction.
            self.active = []
            self.loud = 0
            self.discarding = True
            return None
        if self.quiet >= 32:
            audio = b"".join(self.active) if self.loud >= 7 else None
            self.active = []
            self.loud = 0
            return audio


async def _event(connection):
    event = json.loads(await connection.recv_bytes())
    if event["type"] in ("error", "session.closed"):
        raise RuntimeError("Voice stream unavailable")
    return event


async def _ready(connection):
    async with asyncio.timeout(12):
        while (await _event(connection))["type"] != "session.created":
            pass
        await connection.send(
            {
                "type": "session.update",
                "session": {
                    "type": "transcription",
                    "audio": {
                        "input": {
                            "format": FORMAT,
                            "transcription": {"model": MODEL},
                            "turn_detection": None,
                        }
                    },
                },
            }
        )
        while (await _event(connection))["type"] != "session.updated":
            pass


async def _transcribe(connection, pcm):
    """One pending commit at a time. Finals can precede the acknowledgement."""
    completed = {}
    item_id = None
    async with asyncio.timeout(10):
        for offset in range(0, len(pcm), 9600):
            chunk = base64.b64encode(pcm[offset : offset + 9600]).decode("ascii")
            await connection.send({"type": "input_audio_buffer.append", "audio": chunk})
        await connection.send({"type": "input_audio_buffer.commit"})
        while True:
            event = await _event(connection)
            kind = event["type"]
            if kind == "input_audio_buffer.committed":
                if item_id or not event.get("item_id"):
                    raise RuntimeError("Uncertain audio commit")
                item_id = event["item_id"]
            elif kind in (FINAL, "conversation.item.input_audio_transcription.failed"):
                if event.get("content_index") != 0 or not event.get("item_id"):
                    raise RuntimeError("Unexpected transcript item")
                completed[event["item_id"]] = event.get("transcript") if kind == FINAL else None
            if item_id and item_id in completed:
                text = completed[item_id]
                if (
                    isinstance(text, str)
                    and text.strip()
                    and len(text) <= 300
                    and text.isprintable()
                ):
                    return text.strip()
                return None


async def _stream(connection, sd, on_text, on_status, threshold, generation=int, on_level=None):
    await _ready(connection)
    mic = Audio()
    speech = Speech(threshold)
    turns = asyncio.Queue(maxsize=1)

    def callback(data, frames, timing, flags):
        # PortAudio's thread only copies data and queues it on the application loop.
        mic.loop.call_soon_threadsafe(mic._enqueue, bytes(data), flags.input_overflow)

    async def capture():
        version = generation()
        while True:
            frame = await asyncio.wait_for(mic.mic.get(), 3)
            if mic.overrun:
                raise RuntimeError("Audio overflow")
            dropping = speech.discarding
            if on_level:
                on_level(max(map(abs, memoryview(frame).cast("h"))) / 32768.0)
            pcm = speech.add(frame)
            if speech.loud == 1:
                # A dashboard command during capture supersedes this phrase too.
                version = generation()
            if not dropping and speech.discarding:
                on_status("Long or noisy input skipped. Pause and try a short phrase.")
            if pcm:
                if turns.full():
                    turns.get_nowait()
                turns.put_nowait((speech.epoch, version, pcm))

    async def submit():
        while True:
            epoch, version, pcm = await turns.get()
            if epoch != speech.epoch or version != generation():
                continue
            on_status("Transcribing")
            text = await _transcribe(connection, pcm)
            if epoch == speech.epoch and version == generation() and not mic.overrun and text:
                on_text(text)
            on_status(LISTENING)

    with sd.RawInputStream(
        samplerate=RATE, channels=1, dtype="int16", blocksize=RATE // 50, callback=callback
    ):
        on_status(LISTENING)
        async with asyncio.TaskGroup() as group:
            group.create_task(capture())
            group.create_task(submit())


async def listen(on_text, on_status, generation=int, on_level=None):
    """Deliver finals on the asyncio thread until cancelled.

    Supply a generation counter that advances on newer dashboard requests.
    """
    if not os.getenv("OPENAI_API_KEY", "").strip():
        on_status("Voice off. Set OPENAI_API_KEY or use text.")
        return
    try:
        threshold = int(os.getenv("SCOUT_MIC_RMS", "500"))
        if not 1 <= threshold <= 32767:
            raise ValueError
    except ValueError:
        on_status("Voice off. SCOUT_MIC_RMS must be an integer from 1 to 32767.")
        return
    try:
        import sounddevice as sd
        from openai import AsyncOpenAI

        on_status("Connecting microphone")
        async with (
            AsyncOpenAI(max_retries=0) as client,
            client.realtime.connect(
                extra_query={"intent": "transcription"}, max_retries=0
            ) as connection,
        ):
            await _stream(connection, sd, on_text, on_status, threshold, generation, on_level)
    except (ImportError, OSError):
        on_status("Voice offline. Check the voice dependencies, network and microphone.")
    except Exception:  # noqa: BLE001 - never surface vendor payloads or audio to the UI
        on_status("Voice offline. Check microphone access, model access and network. Use text.")

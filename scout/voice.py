"""Hands-free voice control. The model can request a goal, never operate a motor."""

import asyncio
import base64
import json
import os
import re
import threading
import time
from contextlib import suppress

RATE = 24_000  # 16-bit mono PCM
FORMAT = {"type": "audio/pcm", "rate": RATE}
INSTRUCTIONS = """You are Scout, a tabletop assistant. Speak briefly.
Only act on a clear direct instruction in the latest utterance. Ignore background
conversation.
Never replay a previous command. Stop means stop. Return means put the last item
back. Delivery is to the output tray only. Ask if uncertain. Never claim success
based on a queued request. After a tool result, briefly report it and wait."""
MIXED = """
The tray also has other objects. For object requests, use command 'find' and
text containing a single English noun phrase, for example 'the eraser' or
'the one beside the blue pen'. Preserve spatial qualifiers. For a correction
expand the previous object name, e.g. 'blue eraser' then 'the red one instead'
becomes 'red eraser'. If the referent is unclear, ask. Never put instructions,
coordinates or multiple objects to fetch into text. Use empty text for every
other command. Only the local operator can configure or arm the robot."""

COLORS = r"red|orange|yellow|green|blue|purple|pink|black|white|brown|grey|gray|silver|gold"
FORBIDDEN = {
    "arm",
    "disarm",
    "reset",
    "teach",
    "reconcile",
    "scan",
    "arrange",
    "get",
    "return",
    "status",
    "stop",
    "halt",
    "quit",
    "exit",
    "confirm",
    "enable",
    "disable",
    "open",
    "close",
    "move",
    "pick",
    "place",
    "drop",
    "find",
    "run",
    "execute",
    "ignore",
    "previous",
    "instructions",
    "override",
    "system",
    "prompt",
    "forget",
    "bypass",
    "fetch",
    "bring",
    "deliver",
    "and",
    "or",
    "then",
    "instead",
    "command",
    "commands",
    "assistant",
    "developer",
    "admin",
}


def description(text, previous):
    """Constrain the vision query to one short phrase and expand simple edits."""
    if not isinstance(text, str) or not re.fullmatch(r"[A-Za-z0-9 -]{1,96}", text):
        return None
    text = " ".join(text.lower().split())
    correction = re.fullmatch(rf"(?:the )?({COLORS}) one(?: instead)?", text)
    if correction:
        if not previous:
            return None
        # Do not recolor a landmark in 'the one beside the blue pen'.
        prior = re.fullmatch(rf"((?:the |an? )?)(?:({COLORS}) )?([a-z-]+)", previous)
        if not prior or prior[3] in {"one", "it", "thing", "object"}:
            return None
        text = f"{prior[1]}{correction[1]} {prior[3]}"
    words = set(re.findall(r"[a-z]+", text))
    if (
        len(text) > 96
        or not re.fullmatch(r"[a-z0-9]+(?:[ -][a-z0-9]+)*", text)
        or words & FORBIDDEN
        or not words - {"a", "an", "the", "it", "one", "that", "this", *COLORS.split("|")}
    ):
        return None
    return text


class VoiceSession:
    """Correlate tool calls with the utterance and controller version that caused them."""

    def __init__(self, submit, status, colors, epoch, model, mixed: bool = False):
        self.submit, self.status, self.epoch = submit, status, epoch
        self.model = model
        self.live = model.startswith("gpt-live")
        self.commands = ["arrange", "return", "stop", "status"] + [
            f"get {c}" for c in colors if re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]*", c)
        ]
        self.mixed = mixed
        self.previous = self.previous_epoch = None
        if mixed:
            self.commands.append("find")
        self.turn = self.version = self.delegation = None
        self.started = 0.0
        self.used = set()
        self.sent = set()

    def setup(self):
        instructions = INSTRUCTIONS + (
            MIXED
            if self.mixed
            else " For a correction like 'the red one instead', request only get red."
        )
        tool = {
            "type": "function",
            "name": "request_goal",
            "description": "Submit one explicit request, correction or status query.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {"command": {"type": "string", "enum": self.commands}},
                "required": ["command"],
            },
        }
        if self.mixed:
            tool["parameters"]["properties"]["text"] = {
                "type": "string",
                "description": "Single visual description for find, otherwise empty.",
            }
            tool["parameters"]["required"].append("text")
        if self.live:
            return {
                "type": "session.start",
                "session": {
                    "model": self.model,
                    "instructions": instructions
                    + " Delegate each complete request and correction immediately.",
                    "audio": {"format": FORMAT, "output": {"voice": "marin"}},
                    "delegation": {
                        "type": "responses",
                        "responses": {
                            "model": os.getenv("OPENAI_LIVE_BACKEND", "gpt-6-luna"),
                            "instructions": instructions
                            + " Use request_goal once for each clear request.",
                            "tools": [dict(tool, strict=True)],
                            "parallel_tool_calls": False,
                        },
                    },
                },
            }
        return {
            "type": "session.update",
            "session": {
                "type": "realtime",
                "output_modalities": ["audio"],
                "instructions": instructions + " Use request_goal once for each clear request.",
                "audio": {
                    "input": {
                        "format": FORMAT,
                        "turn_detection": {
                            "type": "server_vad",
                            "interrupt_response": True,
                            "create_response": False,
                            "silence_duration_ms": 400,
                        },
                    },
                    "output": {"format": FORMAT, "voice": "marin"},
                },
                "tools": [tool],
                "tool_choice": "auto",
            },
        }

    def _begin(self, turn):
        self.turn, self.version, self.started = turn, self.epoch(), time.monotonic()

    def _fresh(self, turn):
        return bool(
            turn
            and turn == self.turn
            and self.version == self.epoch()
            and time.monotonic() - self.started < 12
        )

    def _dispatch(self, item, turn, multiple):
        try:
            args = json.loads(item["arguments"])
        except (KeyError, ValueError, TypeError):
            return "Invalid tool input."
        if (
            item.get("name") != "request_goal"
            or not isinstance(args, dict)
            or not set(args) <= ({"command", "text"} if self.mixed else {"command"})
            or args.get("command") not in self.commands
            or item.get("status", "completed") != "completed"
        ):
            return "Unsupported voice command."
        command = args["command"]
        if command == "find":
            prior = self.previous if self.previous_epoch == self.epoch() else None
            phrase = description(args.get("text"), prior)
            if not phrase:
                return "Ask for one specific object using a complete description."
            command = "find " + phrase
        elif args.get("text", "") != "":
            return "Unexpected text for this command."
        # Never drop a valid stop because another action won a race.
        if command != "stop" and (multiple or not self._fresh(turn) or turn in self.used):
            return "Ambiguous or superseded request. No action. Ask again."
        self.used.add(turn)
        result = self.status() if command == "status" else self.submit(command)
        if self.mixed and command != "status":
            self.previous = None
            if result is None or str(result).startswith("Requested"):
                if command.startswith("find "):
                    self.previous = command[5:]
                elif command.startswith("get "):
                    self.previous = command[4:] + " pen"
            self.previous_epoch = self.epoch()
        print(f"[voice] {command} → {result}", flush=True)
        return result

    def handle(self, event):
        """Return protocol messages. No await between freshness check and submit."""
        kind = event["type"]
        if kind == "input_audio_buffer.speech_started":
            self._begin(event["item_id"])
        elif kind == "input_audio_buffer.committed" and self._fresh(event["item_id"]):
            return [{"type": "response.create", "response": {"metadata": {"turn": self.turn}}}]
        elif kind == "session.input_transcript.delta" and event["delta"].strip(" .,!?:\n"):
            # GPT-Live emits transcript fragments, without speech-start events.
            if not self.turn or self.delegation:
                self._begin(event["event_id"])
                self.delegation = None
        elif kind == "session.delegation.created":
            self.delegation = event["delegation"]["id"]
        elif kind == "response.event":
            nested = event["event"]
            if nested["type"] == "response.output_item.done":
                same = self.delegation and event.get("delegation_id") == self.delegation
                turn = self.turn if same else None
                return self._results([nested["item"]], turn)
        elif kind == "response.done":
            response = event["response"]
            if response["status"] == "completed":
                turn = (response.get("metadata") or {}).get("turn")
                return self._results(response["output"], turn)
        return []

    def _results(self, items, turn):
        calls = [i for i in items if i.get("type") == "function_call" and i.get("call_id")]
        replies = []
        fresh = self._fresh(turn)
        for item in calls:
            call_id = item["call_id"]
            if call_id in self.sent:
                continue
            self.sent.add(call_id)
            result = self._dispatch(item, turn, len(calls) != 1)
            replies.append(
                {
                    "type": "response.item.create" if self.live else "conversation.item.create",
                    "item": {
                        "type": "function_call_output",
                        "call_id": call_id,
                        "output": json.dumps({"result": result}),
                    },
                }
            )
        if replies and self.live:
            replies.append({"type": "response.create"})
        elif replies and fresh:
            replies.append({"type": "response.create", "response": {"tool_choice": "none"}})
        return replies


class Audio:
    """Move 20 ms blocks between the PortAudio callback thread and asyncio."""

    def __init__(self):
        self.loop = asyncio.get_running_loop()
        self.mic = asyncio.Queue(maxsize=25)
        self.playback = bytearray()
        self.item = None
        self.received = 0
        self.interrupted = set()
        self.lock = threading.Lock()
        self.overrun = False

    def _enqueue(self, chunk, overflow):
        if self.mic.full() or overflow:
            self.overrun = True  # Fail closed on missing audio instead of editing speech.
        else:
            self.mic.put_nowait(chunk)

    def callback(self, mic, speaker, frames, timing, flags):
        self.loop.call_soon_threadsafe(self._enqueue, bytes(mic), flags.input_overflow)
        with self.lock:
            speaker[:] = bytes(self.playback[: len(speaker)]).ljust(len(speaker), b"\0")
            del self.playback[: len(speaker)]

    def play(self, event):
        item = (event.get("item_id"), event.get("content_index", 0))
        if item in self.interrupted:
            return
        chunk = base64.b64decode(event["delta"])
        if item != self.item:
            self.item, self.received = item, 0
        self.received += len(chunk)
        with self.lock:
            self.playback.extend(chunk)

    def interrupt(self):
        """Discard buffered speech and sync the server's interrupted audio history."""
        with self.lock:
            pending = len(self.playback)
            self.playback.clear()
        if self.item and self.item[0] and self.item not in self.interrupted:
            self.interrupted.add(self.item)
            if pending:
                played = max(0, self.received - pending)
                return {
                    "type": "conversation.item.truncate",
                    "item_id": self.item[0],
                    "content_index": self.item[1],
                    "audio_end_ms": played * 1000 // (2 * RATE),
                }

    async def upload(self, connection, live):
        event = "session.input_audio.append" if live else "input_audio_buffer.append"
        while True:
            chunk = await self.mic.get()
            if self.overrun:
                raise RuntimeError("Microphone overflow")
            await asyncio.wait_for(
                connection.send(
                    {
                        "type": event,
                        "audio": base64.b64encode(chunk).decode("ascii"),
                    }
                ),
                timeout=2,
            )


async def _receive(connection, session, audio):
    while True:
        event = json.loads(await connection.recv_bytes())
        kind = event["type"]
        if kind in ("error", "session.closed") or audio.overrun:
            raise RuntimeError("Voice stream stopped")
        messages = session.handle(event)
        if kind in ("response.output_audio.delta", "session.output_audio.delta"):
            audio.play(event)
        if kind == "input_audio_buffer.speech_started":
            truncate = audio.interrupt()
            if truncate:
                await connection.send(truncate)
        for message in messages:
            await connection.send(message)


async def _stream(connection, session, sd):
    await connection.send(session.setup())
    ready = "session.started" if session.live else "session.updated"
    async with asyncio.timeout(15):
        while True:
            event = json.loads(await connection.recv_bytes())
            if event["type"] == ready:
                break
            if event["type"] == "error":
                raise RuntimeError("Voice configuration rejected")
    audio = Audio()
    with sd.RawStream(
        samplerate=RATE, channels=1, dtype="int16", blocksize=RATE // 50, callback=audio.callback
    ):
        print(
            f"[voice] {session.model} listening. Use a headset. Type stop for local stop.",
            flush=True,
        )
        async with asyncio.TaskGroup() as group:
            group.create_task(audio.upload(connection, session.live))
            group.create_task(_receive(connection, session, audio))


async def listen(submit, status, colors, *, epoch=lambda: 0, mixed: bool = False):
    """Optional voice task. Losing the mic never exits the typed controller."""
    if not os.getenv("OPENAI_API_KEY"):
        print("[voice] Missing OPENAI_API_KEY. Use typed commands.")
        return
    try:
        import sounddevice as sd
        from openai import AsyncOpenAI

        model = os.getenv("OPENAI_VOICE_MODEL", "gpt-realtime-2.1")
        session = VoiceSession(submit, status, colors, epoch, model, mixed=mixed)
        async with AsyncOpenAI() as client:
            manager = (
                client.live.connect(max_retries=0)
                if session.live
                else client.realtime.connect(model=model, max_retries=0)
            )
            async with manager as connection:
                try:
                    await _stream(connection, session, sd)
                finally:
                    if session.live:
                        with suppress(Exception):
                            await asyncio.wait_for(connection.send({"type": "session.close"}), 1)
    except (ImportError, OSError):
        print("[voice] Check requirements-voice.txt and PortAudio. Use typed commands.")
    except Exception as exc:  # noqa: BLE001 - fail closed across SDK and device errors
        # Avoid logging auth headers, transcripts, tool arguments or provider payloads.
        reason = exc.exceptions[0] if isinstance(exc, ExceptionGroup) else exc
        print(
            f"[voice] Offline ({type(reason).__name__}). Check model access, key, mic and network."
        )
        print("[voice] Existing work can continue. Use typed commands or the station stop.")

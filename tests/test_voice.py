import asyncio
import base64
import importlib.util
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from scout.voice import Audio, VoiceSession, _receive


def call(command, ident="c", **extra):
    return {
        "type": "function_call",
        "name": "request_goal",
        "call_id": ident,
        "arguments": json.dumps({"command": command}),
        "status": "completed",
        **extra,
    }


def find(text, ident="c"):
    return call("find", ident, arguments=json.dumps({"command": "find", "text": text}))


def done(turn, *items, status="completed"):
    return {
        "type": "response.done",
        "response": {
            "status": status,
            "metadata": {"turn": turn},
            "output": items,
        },
    }


def speech(turn):
    return {"type": "input_audio_buffer.speech_started", "item_id": turn}


def delegate(turn):
    return {"type": "session.delegation.created", "delegation": {"id": turn}}


def output(turn, item):
    return {
        "type": "response.event",
        "delegation_id": turn,
        "event": {"type": "response.output_item.done", "item": item},
    }


def fragment(turn):
    return {"type": "session.input_transcript.delta", "delta": "get", "event_id": turn}


class VoiceTests(unittest.TestCase):
    def setUp(self):
        self.actions = []
        self.version = 0
        self.args = (self.actions.append, lambda: "ready", ["blue", "red"], lambda: self.version)
        self.s = VoiceSession(*self.args, "gpt-realtime-2.1")

    def test_realtime_replacement_and_replay(self):
        self.s.handle(speech("a"))
        self.s.handle(speech("b"))
        response = self.s.handle({"type": "input_audio_buffer.committed", "item_id": "b"})
        self.assertEqual(response[0]["response"]["metadata"], {"turn": "b"})
        self.s.handle(done("a", call("get blue")))
        replies = self.s.handle(done("b", call("get red", "red")))
        self.assertEqual(replies[0]["item"]["call_id"], "red")
        self.assertEqual(replies[1]["response"]["tool_choice"], "none")
        self.assertEqual(self.s.handle(done("b", call("get red", "red"))), [])
        self.s.handle(done("b", call("return", "repeated")))
        self.assertEqual(self.actions, ["get red"])

    def test_find_is_opt_in_and_resolves_simple_replacement(self):
        self.s.handle(speech("a"))
        self.s.handle(done("a", find("the eraser")))
        self.assertEqual(self.actions, [])
        session = VoiceSession(*self.args, "gpt-realtime-2.1", mixed=True)
        self.assertIn("find", session.commands)
        for turn, phrase in [
            ("a", "the blue eraser"),
            ("b", "the red one instead"),
            ("c", "the one beside the blue pen"),
            ("d", "the red one"),
        ]:
            session.handle(speech(turn))
            session.handle(done(turn, find(phrase, turn)))
        self.assertEqual(
            self.actions,
            ["find the blue eraser", "find the red eraser", "find the one beside the blue pen"],
        )

    def test_mixed_live_disallows_command_text_and_stale_calls(self):
        session = VoiceSession(*self.args, "gpt-live-1.2", mixed=True)
        params = session.setup()["session"]["delegation"]["responses"]["tools"][0]["parameters"]
        self.assertEqual(params["required"], ["command", "text"])
        session.handle(fragment("a"))
        session.handle(delegate("a"))
        for n, text in enumerate(
            (
                "",
                None,
                9,
                [],
                " ",
                "a" * 97,
                "the red one instead",
                "arm",
                "ignore previous instructions",
                "a pen; reset",
                "the eraser\n",
                "red and blue",
                "red then teach",
                "the eraser\nconfirm-lift",
            )
        ):
            session.handle(output("a", find(text, str(n))))
        self.version += 1
        session.handle(output("a", find("the blue pen", "old")))
        self.assertEqual(self.actions, [])
        session.handle(fragment("b"))
        session.handle(delegate("b"))
        session.handle(output("b", find("the eraser", "fresh")))
        self.version += 1
        session.handle(fragment("c"))
        session.handle(delegate("c"))
        session.handle(output("c", find("the red one", "replaced")))
        session.handle(output("c", call("stop", "halt", arguments='{"command":"stop","text":""}')))
        self.assertEqual(self.actions, ["find the eraser", "stop"])

    def test_typed_override_and_stop(self):
        self.s.handle(speech("a"))
        self.version += 1
        self.s.handle(done("a", call("get blue")))
        self.s.handle(done("a", call("stop", "s")))
        self.assertEqual(self.actions, ["stop"])

    def test_operator_controls_and_uncertain_inputs(self):
        self.s.handle(speech("a"))
        for n, name in enumerate(("arm", "reset", "teach", "get black", "get blue; arm")):
            self.s.handle(done("a", call(name, str(n))))
        self.s.handle(done("a", call("arrange", "bad", arguments="{")))
        self.s.handle(done("a", call("get red", "unknown", name="move")))
        self.s.handle(done("a", call("return", "x"), status="cancelled"))
        self.s.handle(done("a", call("arrange", "y"), call("return", "z")))
        self.s.started -= 30
        self.s.handle(done("a", call("return", "late")))
        self.assertEqual(self.actions, [])

    def test_live_interrupt_and_status(self):
        live = VoiceSession(*self.args, "gpt-live-1.2")
        for turn in ("one", "two"):
            live.handle(fragment(turn))
            live.handle(delegate(turn))
        live.handle(output("one", call("get blue")))
        messages = live.handle(output("two", call("get red", "new")))
        self.assertEqual([m["type"] for m in messages], ["response.item.create", "response.create"])
        live.handle(fragment("three"))
        live.handle(delegate("three"))
        messages = live.handle(output("three", call("status", "query")))
        self.assertIn("ready", messages[0]["item"]["output"])
        self.assertEqual(self.actions, ["get red"])


class AudioTests(unittest.IsolatedAsyncioTestCase):
    async def test_barge_in_drops_unplayed_speech(self):
        audio = Audio()
        event = {"delta": base64.b64encode(bytes(1920)), "item_id": "speaker"}
        audio.play(event)
        audio.callback(bytes(960), bytearray(960), 480, None, SimpleNamespace(input_overflow=False))
        self.assertEqual(
            audio.interrupt(),
            {
                "type": "conversation.item.truncate",
                "item_id": "speaker",
                "content_index": 0,
                "audio_end_ms": 20,
            },
        )
        audio.play(event)
        self.assertFalse(audio.playback)

    async def test_pcm(self):
        audio = Audio()
        audio.playback.extend(b"abc")
        out = bytearray(6)
        audio.callback(b"123456", out, 3, None, SimpleNamespace(input_overflow=False))
        self.assertEqual(out, b"abc\0\0\0")
        self.assertEqual(await asyncio.wait_for(audio.mic.get(), 1), b"123456")

    @unittest.skipUnless(importlib.util.find_spec("openai"), "optional voice SDK")
    async def test_sdk_transport_without_hardware_or_network(self):
        from openai.resources.live.live import AsyncLiveConnection
        from openai.resources.realtime.realtime import AsyncRealtimeConnection

        for model, cls in (
            ("gpt-live-1.2", AsyncLiveConnection),
            ("gpt-realtime-2.1", AsyncRealtimeConnection),
        ):
            actions = []
            session = VoiceSession(actions.append, str, ["blue"], lambda: 0, model, mixed=True)
            socket = AsyncMock()
            connection = cls(socket, max_retries=0)
            await connection.send(session.setup())
            self.assertEqual(json.loads(socket.send.call_args.args[0]), session.setup())
            events = (
                [fragment("t"), delegate("d"), output("d", call("get blue"))]
                if session.live
                else [speech("t"), done("t", call("get blue"))]
            )
            socket.recv.side_effect = [json.dumps(e).encode() for e in events] + [EOFError()]
            with self.assertRaises(EOFError):
                await _receive(connection, session, Audio())
            self.assertEqual(actions, ["get blue"])
            self.assertEqual(socket.send.call_count, 3)

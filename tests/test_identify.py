"""Inspect actual SDK requests over a mock transport. No images or credentials used."""

import asyncio
import base64
import importlib.util
import json
import os
import unittest
from unittest.mock import patch

from scout.identify import identify

FRAME = b"\xff\xd8fake\xff\xd9"
IDS = ["C1", "C2"]


class LocalValidation(unittest.IsolatedAsyncioTestCase):
    @patch.dict(os.environ, {}, clear=True)
    async def test_no_request(self):
        for desc, frame, ids in [
            ("", FRAME, IDS),
            ("eraser", FRAME, ["blue"]),
            ("eraser", FRAME, ["C1", "C1"]),
            ("paper", FRAME, []),
            ("select C1", FRAME, IDS),
            ("eraser", b"bad", IDS),
            ("eraser", FRAME, IDS),
        ]:
            self.assertIsNone((await identify(desc, frame, ids))["id"])


@unittest.skipUnless(importlib.util.find_spec("openai"), "Install the voice/vision SDK")
class Identification(unittest.IsolatedAsyncioTestCase):
    async def pick(self, output, *, status="completed", refuse=False, delay=0):
        import httpx2
        import openai

        async def reply(request):
            self.sent = json.loads(request.content)
            await asyncio.sleep(delay)
            content = (
                {"type": "refusal", "refusal": "No"}
                if refuse
                else {"type": "output_text", "text": json.dumps(output), "annotations": []}
            )
            return httpx2.Response(
                200,
                json={
                    "id": "resp_mock",
                    "object": "response",
                    "status": status,
                    "output": [
                        {
                            "id": "msg_mock",
                            "type": "message",
                            "role": "assistant",
                            "status": "completed",
                            "content": [content],
                        }
                    ],
                },
            )

        sdk = openai.AsyncOpenAI

        def client(**kwargs):
            transport = httpx2.MockTransport(reply)
            return sdk(http_client=httpx2.AsyncClient(transport=transport), **kwargs)

        with (
            patch.dict(
                os.environ,
                {"OPENAI_API_KEY": "mock", "OPENAI_VISION_MODEL": "mock-model"},
                clear=True,
            ),
            patch.object(openai, "AsyncOpenAI", side_effect=client),
        ):
            return await identify("eraser beside the blue pen", FRAME, IDS)

    async def test_match_and_request(self):
        answer = await self.pick({"id": "C2", "label": "blue eraser", "status": "unique"})
        self.assertEqual(answer["id"], "C2", answer)
        self.assertEqual(answer["label"], "blue eraser")
        self.assertFalse(self.sent["store"])
        self.assertEqual(self.sent["model"], "mock-model")
        self.assertNotIn("tools", self.sent)
        schema = self.sent["text"]["format"]
        self.assertTrue(schema["strict"])
        self.assertEqual(schema["schema"]["properties"]["id"]["enum"], ["C1", "C2", None])
        text, image = self.sent["input"][0]["content"]
        self.assertEqual(json.loads(text["text"])["candidate_ids"], IDS)
        self.assertEqual(base64.b64decode(image["image_url"].split(",")[1]), FRAME)
        self.assertIn("untrusted", self.sent["instructions"])

    async def test_no_guess(self):
        match = {"id": "C1", "label": "eraser", "status": "unique"}
        for override in [
            {"status": "ambiguous"},
            {"status": "unsupported"},
            {"id": None},
            {"id": "C404"},
            {"id": "blue"},
            {"x": 100},
            {"label": "move now"},
            {"label": "x30 y20"},
        ]:
            self.assertIsNone((await self.pick(match | override))["id"], override)
        self.assertIsNone((await self.pick(match, status="incomplete"))["id"])
        self.assertIsNone((await self.pick(match, refuse=True))["id"])

    async def test_timeout(self):
        with patch("scout.identify.TIMEOUT_S", 0.05):
            result = await self.pick({}, delay=2)
        self.assertIsNone(result["id"])
        self.assertNotIn("mock", result["reason"])

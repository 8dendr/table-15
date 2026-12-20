"""No camera or model access. Uses the same calibrated synthetic station as the pen tests."""

import json
import unittest

from scout import candidates
from tests import test_vision as fixtures

if fixtures.cv:
    import cv2 as cv
    import numpy as np

    from scout.vision import Vision


class DescriptorTest(unittest.TestCase):
    def test_descriptors_ignore_pose_and_id(self):
        a = {
            "id": "C1",
            "valid": True,
            "descriptor": [0.5] * 12,
            "area": 420,
            "length": 30,
            "width": 14,
            "pose": [0, 0, 0],
        }
        self.assertTrue(candidates.matches(a, dict(a, id="C7", pose=[50, 20, 90])))
        for change in (
            {"valid": False},
            {"descriptor": [1] * 12},
            {"descriptor": [float("nan")] * 12},
            {"length": 66},
            {"width": 0},
            {"area": 300},
        ):
            self.assertFalse(candidates.matches(a, {**a, **change}))
        self.assertFalse(candidates.matches(a, None))


@unittest.skipUnless(fixtures.cv, "install requirements-vision.txt")
class MixedTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.fixture = fixtures.VisionTest()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tmp.cleanup)
        self.cfg = self.fixture.cfg
        self.cfg["mixed"] = {}
        self.cfg.pop("box")
        self.reset_scene()
        self.vision = Vision(self.cfg, self.fixture.snapshot)

    def reset_scene(self):
        self.frame = self.fixture.blank("absent")
        self.fixture.frames["overhead"] = self.frame

    def block(self, x, y, angle=0, color=(0, 140, 255), length=75):
        corners = cv.boxPoints(((x, y), (length, 34), angle))
        cv.fillConvexPoly(self.frame, corners.astype("int32"), color)

    async def test_rotated_reidentification(self):
        self.block(140, 145)
        self.fixture.pen()
        scene = await self.vision.scan()
        a = json.loads(json.dumps(scene["candidates"][0]))
        self.assertTrue(a["valid"])
        self.assertEqual(a["id"], "C1")
        self.assertEqual(a["obstacle"], scene["unknown"][0])
        self.assertIn("blue", scene["pens"])
        image = cv.imdecode(
            np.frombuffer(self.vision.annotated_jpeg, dtype=np.uint8), cv.IMREAD_COLOR
        )
        self.assertEqual(image.shape, (460, 560, 3))
        self.reset_scene()
        self.block(450, 360, 37)
        self.block(140, 155, color=(140, 210, 45))
        scene = await self.vision.scan()
        b, c = scene["candidates"]
        self.assertTrue(candidates.matches(a, c))
        self.assertFalse(candidates.matches(a, b))
        self.assertNotEqual(a["id"], c["id"])

    async def test_contact_and_duplicates_rejected(self):
        self.block(140, 150)
        self.block(350, 340)
        objects = (await self.vision.scan())["candidates"]
        self.assertEqual(len(objects), 2)
        self.assertFalse(any(o["valid"] for o in objects))
        self.reset_scene()
        self.block(240, 150)
        self.block(240, 170, 80)
        self.assertFalse((await self.vision.scan())["candidates"][0]["valid"])
        self.reset_scene()
        self.block(240, 150)
        self.block(240, 190, color=(140, 210, 45))
        self.assertFalse(any(o["valid"] for o in (await self.vision.scan())["candidates"]))

    async def test_mixed_inspection(self):
        self.cfg["colors"] = {}
        self.block(250, 170)
        target = (await self.vision.scan())["candidates"][0]
        self.assertTrue(await self.vision.verify_empty())
        self.assertFalse(await self.vision.verify_object(target))
        self.frame[290:360, 675:728] = (0, 140, 255)
        self.assertTrue(await self.vision.verify_object(target))
        self.assertFalse(await self.vision.verify_empty())
        self.frame[290:360, 675:728] = (140, 210, 45)
        self.assertFalse(await self.vision.verify_object(target))

    async def test_change_invalidates_image(self):
        self.block(240, 240)
        await self.vision.scan()
        self.assertIsNotNone(self.vision.annotated_jpeg)

        async def changed(_):
            if self.fixture.n == 3:
                self.block(240, 240, color=(140, 210, 45))
            return self.fixture.encode(self.frame)

        self.vision.snapshot = changed
        with self.assertRaisesRegex(RuntimeError, "Object changed"):
            await self.vision.scan()
        self.assertIsNone(self.vision.annotated_jpeg)

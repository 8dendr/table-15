"""Synthetic fixtures exercise the same processing path as live camera data."""

import json
import tempfile
import unittest
from pathlib import Path

try:
    import cv2 as cv
    import numpy as np
except ImportError:
    cv = None

if cv:
    from scout.vision import Vision, angle_error


@unittest.skipUnless(cv, "install requirements-vision.txt to exercise image processing")
class VisionTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg = json.loads((Path(__file__).parents[1] / "docs/vision.example.json").read_text())
        self.cfg["source"], self.cfg["camera"] = "rua", "overhead"
        self.cfg["box"]["lift"].update(source="rua", camera="side")
        self.n = 0
        self.frames = {}
        for state in ("closed", "open", "absent"):
            path = str(Path(self.tmp.name) / f"{state}.png")
            self.cfg["references"][state] = path
            assert cv.imwrite(path, self.blank(state))
        self.vision = Vision(self.cfg, self.snapshot)
        self.frames["overhead"] = self.blank("closed")

    async def snapshot(self, camera):
        return self.encode(self.frames[camera])

    def encode(self, raw):
        self.n += 1
        # Sensor noise outside the workspace distinguishes successive frames.
        image = raw.copy()
        image[0:12, 0:12] = (10 * self.n, 0, 0)
        return cv.imencode(".jpg", image, [cv.IMWRITE_JPEG_QUALITY, 99])[1].tobytes()

    def blank(self, state):
        raw = np.full((640, 800, 3), 240, np.uint8)
        for u, v, *_ in self.cfg["markers"]:
            cv.circle(raw, (u, v), 6, (0, 255, 255), -1)
        if state != "absent":
            box = self.cfg["box"]
            for key, bgr in [
                ("base", (0, 255, 0)),
                ("closed" if state == "closed" else "open", (255, 0, 255)),
                ("inside", (255, 255, 0)),
            ]:
                if state == "closed" and key == "inside":
                    continue
                x, y = box[key]
                cv.circle(raw, (2 * x - 160, 310 - 2 * y), 7, bgr, -1)
        return raw

    def pen(self, x=200, y=0, bgr=(255, 0, 0), angle=0):
        corners = cv.boxPoints(((2 * x - 160, 310 - 2 * y), (210, 20), -angle))
        cv.fillConvexPoly(self.frames["overhead"], corners.astype("int32"), bgr)

    async def test_world_pose_and_unknown(self):
        self.pen(angle=26)
        self.pen(200, 68, (0, 0, 255))
        self.pen(200, -75, (20, 20, 20))
        cv.circle(self.frames["overhead"], (470, 310), 24, (0, 128, 255), -1)
        scene = await self.vision.scan()
        self.assertEqual(scene["box"], "closed")
        self.assertEqual(set(scene["pens"]), {"red", "blue", "black"})
        x, y, t = scene["pens"]["blue"]
        self.assertAlmostEqual(x, 200, delta=1)
        self.assertAlmostEqual(y, 0, delta=1)
        self.assertLess(angle_error(t, 26), 1)
        self.assertEqual(len(scene["unknown"]), 1)

    async def test_open_and_held(self):
        self.frames["overhead"] = self.blank("open")
        self.pen(328, -65, (20, 20, 20))
        self.frames["overhead"][309:330, 679:720] = (255, 0, 0)
        scene = await self.vision.scan()
        self.assertIn("black", scene["pens"])
        self.assertEqual(scene["box"], "open")
        self.assertTrue(await self.vision.verify_held("blue"))
        self.assertFalse(await self.vision.verify_held("red"))

    async def test_duplicate(self):
        self.pen()
        self.pen(200, 65)
        with self.assertRaisesRegex(RuntimeError, "Duplicate"):
            await self.vision.scan()

    async def test_missing_markers(self):
        self.frames["overhead"][40:80, 20:60] = 240
        with self.assertRaisesRegex(RuntimeError, "dot"):
            await self.vision.scan()

    async def test_frozen(self):
        frame = self.encode(self.frames["overhead"])

        async def frozen(_):
            return frame

        self.vision.snapshot = frozen
        with self.assertRaisesRegex(RuntimeError, "Repeated"):
            await self.vision.scan()

    async def test_side_lift(self):
        side = np.full((480, 640, 3), 240, np.uint8)
        self.frames["side"] = side
        cv.circle(side, (401, 350), 7, (0, 255, 0), -1)
        cv.circle(side, (320, 235), 7, (255, 0, 255), -1)
        self.assertTrue(await self.vision.verify_lift())
        cv.circle(side, (320, 300), 7, (255, 0, 255), -1)
        self.assertFalse(await self.vision.verify_lift())

    async def test_park_clear(self):
        self.assertTrue((await self.vision.scan())["park_clear"])
        cv.circle(self.frames["overhead"], (490, 165), 20, (0, 0, 0), -1)
        self.assertFalse((await self.vision.scan())["park_clear"])

    async def test_wrong_box_state(self):
        self.frames["overhead"] = self.blank("open")
        # Open handle marker but no view into the box.
        cv.circle(self.frames["overhead"], (566, 384), 14, (240, 240, 240), -1)
        with self.assertRaisesRegex(RuntimeError, "interior"):
            await self.vision.scan()

    async def test_box_absent_and_empty_target(self):
        self.cfg.pop("box")
        self.frames["overhead"] = self.blank("absent")
        scene = await self.vision.scan()
        self.assertEqual(scene["box"], "absent")
        self.assertEqual(scene["pens"], {})
        self.assertFalse(await self.vision.verify_held("black"))

    async def test_partially_occluded_pen(self):
        self.pen()
        cv.rectangle(self.frames["overhead"], (200, 250), (220, 340), (150, 10, 170), -1)
        scene = await self.vision.scan()
        self.assertFalse(scene["pens"])
        self.assertTrue(scene["unknown"])

    async def test_unstable_pose(self):
        async def moving(_):
            self.frames["overhead"] = self.blank("closed")
            self.pen(y=self.n * 12)
            return self.encode(self.frames["overhead"])

        self.vision.snapshot = moving
        with self.assertRaisesRegex(RuntimeError, "Moving pen"):
            await self.vision.scan()

    async def test_changing_camera_scale(self):
        self.cfg["markers"][4][2] += 7
        with self.assertRaisesRegex(RuntimeError, "Check dot"):
            await self.vision.scan()

    async def test_never_overwrite_blank(self):
        path = Path(self.tmp.name) / "blank.png"
        await self.vision.capture_reference(path, "closed")
        with self.assertRaises(FileExistsError):
            await self.vision.capture_reference(path, "closed")

    async def test_empty_verification(self):
        self.assertTrue(await self.vision.verify_empty())
        for color in [(255, 0, 0), (0, 0, 255), (0, 0, 0), (0, 255, 0)]:
            self.frames["overhead"][302:330, 670:720] = color
            self.assertFalse(await self.vision.verify_empty())

    async def test_empty_requires_both_frames(self):
        async def intermittent(_):
            if self.n == 1:
                self.frames["overhead"][302:330, 670:720] = (255, 0, 0)
            return self.encode(self.frames["overhead"])

        self.vision.snapshot = intermittent
        self.assertFalse(await self.vision.verify_empty())

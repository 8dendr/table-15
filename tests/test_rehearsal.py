"""Replay production camera and planner paths without any hardware."""

import unittest
from copy import deepcopy
from importlib.util import find_spec
from unittest.mock import patch

from scout.errors import StationError
from scout.setup import template

if find_spec("cv2"):
    from scout.rehearsal import Vision, rehearse


@unittest.skipUnless(find_spec("cv2"), "install requirements-vision.txt")
class RehearsalTests(unittest.TestCase):
    def test_swap_uses_buffer_and_leaves_worksheet_unchanged(self):
        cfg = template()
        cfg["vision"].update(source="usb", camera=1)
        original = deepcopy(cfg)
        with patch.object(Vision, "_usb", side_effect=AssertionError("USB opened")):
            report = rehearse(cfg)
        self.assertEqual(cfg, original)
        self.assertIn("black hidden", report[0])
        self.assertIn("black visible", report[1])
        self.assertEqual(
            report[2:-1],
            [
                "black • toolbox → right verified",
                "blue • middle → buffer verified",
                "red • left → middle verified",
                "blue • buffer → left verified",
            ],
        )
        self.assertTrue(report[-1].endswith("blue, red, black"))

    def test_camera_drift_fails_against_fixed_image(self):
        cfg = template()
        cfg["vision"]["markers"][0][0] += 25
        with self.assertRaisesRegex(StationError, "dot"):
            rehearse(cfg)

    def test_unexpected_pen_after_first_move_stops_replay(self):
        scan = Vision.scan
        count = 0

        async def shifted(vision):
            nonlocal count
            scene = await scan(vision)
            count += 1
            if count == 3:
                scene["pens"]["black"][0] += 20
            return scene

        with (
            patch.object(Vision, "scan", shifted),
            self.assertRaisesRegex(StationError, "Unexpected black pen pose"),
        ):
            rehearse(template())
        self.assertEqual(count, 3)

    def test_planner_cannot_claim_completion_early(self):
        with (
            patch("scout.planner.arrange", return_value=None),
            self.assertRaisesRegex(StationError, "before the target"),
        ):
            rehearse(template())

"""Regression tests for the fictional, rounded depth observations."""

import unittest

import numpy as np
from calibrate import fit, read, verify
from rehearse import EXAMPLE, rehearse


class SyntheticRehearsal(unittest.TestCase):
    def setUp(self):
        self.data = read(EXAMPLE)

    def test_fixture_matches_fictional_survey(self):
        targets = read(EXAMPLE.with_name("targets.example.json"))["points"]
        for i, (target, point) in enumerate(
            zip(targets, self.data["points"], strict=True)
        ):
            x, y, z = target["base_mm"]
            depth = 600 - z
            pixel = [round(320 + (x - 215) * 384 / depth), round(240 - y * 384 / depth)]
            expected = dict(target, pixel=pixel, depth_mm=depth + (0, 1, -1)[i % 3])
            self.assertEqual(point, expected)

    def test_rounded_measurements_recover_known_pose(self):
        report = rehearse(self.data)
        self.assertEqual(set(report), {"source", "fit", "holdout"})
        self.assertEqual(report["source"], "synthetic")
        self.assertEqual(report["fit"]["count"], 6)
        self.assertEqual(report["holdout"]["count"], 3)
        self.assertAlmostEqual(report["fit"]["rms_mm"], 0.971, places=3)
        self.assertAlmostEqual(report["holdout"]["rms_mm"], 1.204, places=3)
        transform = np.array(fit(self.data)["camera_from_base_mm"])
        np.testing.assert_allclose(transform[:3, :3], np.diag([1, -1, -1]), atol=0.002)
        np.testing.assert_allclose(transform[:3, 3], [-215, 0, 600], atol=0.5)

    def test_reject_bad_check_target(self):
        self.data["points"][-1]["depth_mm"] += 25
        with self.assertRaisesRegex(ValueError, "holdout failed.*'I'"):
            rehearse(self.data)

    def test_keep_sources_separate(self):
        for change in ({"source": "D435"}, {"captured_unix_nano": 42}):
            with self.assertRaisesRegex(ValueError, "requires synthetic"):
                rehearse(dict(self.data, **change))
        other = {
            "source": "D435",
            "intrinsics": self.data["intrinsics"],
            "offset_mm": [0, 0, 0],
        }
        with self.assertRaisesRegex(ValueError, "different observation source"):
            verify(fit(self.data), [other])

"""Offline synthetic checks. No RealSense or robot connection."""

import json
import unittest
from pathlib import Path

import numpy as np

from calibrate import fit, verify
from d435 import depth_patch


K = dict(width=640, height=480, fx=410, fy=420, ppx=315, ppy=243)
T = np.array(
    [[0.0, -1.0, 0.0, 20.0], [-1.0, 0.0, 0.0, 205.0], [0.0, 0.0, -1.0, 660.0], [0.0, 0.0, 0.0, 1.0]]
)


def project(xyz):
    x, y, z, _ = T @ [*xyz, 1.0]
    return dict(pixel=[315 + 410 * x / z, 243 + 420 * y / z], depth_mm=z)


def observations():
    path = Path(__file__).with_name("targets.example.json")
    data = json.loads(path.read_text())
    data.update(source="synthetic", intrinsics=K)
    for p in data["points"]:
        p.update(project(p["base_mm"]))
    return data


def sample(n):
    arm = {
        "mode": "holding",
        "interlocks": [],
        "sampled_unix_nano": str(n),
        "measured_joints_degrees": [n, 10, 5, 2, -7],
        "gripper_opening": 0.2,
        "tool": {"position_mm": [150 + n, 5, 80], "quaternion": [0, 0, 2**-0.5, 2**-0.5]},
    }
    return dict(
        source="synthetic",
        intrinsics=K,
        arm=arm,
        offset_mm=[20, 0, 0],
        points=[project([150 + n, 25, 80])],
    )


class Registration(unittest.TestCase):
    def test_known_rigid_transform(self):
        result = fit(observations())
        np.testing.assert_allclose(result["camera_from_base_mm"], T, atol=1e-9)
        np.testing.assert_allclose(result["base_from_camera_mm"] @ T, np.eye(4), atol=1e-9)
        self.assertLess(result["holdout"]["max_mm"], 1e-9)

    def test_independent_holdout(self):
        data = observations()
        data["points"][-1]["depth_mm"] += 4
        result = fit(data)
        self.assertGreater(result["holdout"]["max_mm"], 3)
        np.testing.assert_allclose(result["camera_from_base_mm"], T, atol=1e-9)
        data["points"][-1]["depth_mm"] += 25
        with self.assertRaisesRegex(ValueError, "holdout"):
            fit(data)

    def test_missing_data(self):
        for value in [0, np.nan, -1, 65535]:
            data = observations()
            data["points"][0]["depth_mm"] = value
            with self.assertRaises(ValueError):
                fit(data)

    def test_geometry_and_duplicates(self):
        data = observations()
        data["points"][-1] = data["points"][1]
        with self.assertRaisesRegex(ValueError, "unique"):
            fit(data)
        data = observations()
        for p in data["points"]:
            p["base_mm"][2] = 0
        with self.assertRaisesRegex(ValueError, "heights"):
            fit(data)

    def test_pose_samples(self):
        reg = fit(observations())
        result = verify(reg, [sample(3), sample(5)])
        self.assertLess(result["marker"]["max_mm"], 1e-9)
        self.assertEqual(result["sample_min_deg"][0], 3)
        self.assertEqual(result["sample_max_deg"][0], 5)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            verify(reg, [sample(3), sample(3)])
        s = sample(1)
        s["arm"]["tool"]["position_mm"][1] += 17
        with self.assertRaisesRegex(ValueError, "verification failed"):
            verify(reg, [s])
        with self.assertRaisesRegex(ValueError, "profile"):
            verify(reg, [dict(s, source="D435")])

    def test_patch(self):
        z = np.full((10, 10), 590.0)
        self.assertEqual(depth_patch(z, 5, 5), 590)
        z[3:5] = 622
        with self.assertRaisesRegex(ValueError, "Mixed"):
            depth_patch(z, 5, 5)
        z[3:5] = 0
        with self.assertRaisesRegex(ValueError, "Missing"):
            depth_patch(z, 5, 5)


if __name__ == "__main__":
    unittest.main()

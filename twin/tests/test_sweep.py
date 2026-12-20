"""Cross-check the continuous one-joint height analysis against direct mesh poses."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
try:
    import numpy as np
except ImportError:
    np = None
else:
    import sweep


@unittest.skipIf(np is None, "Install NumPy to check the sweep geometry")
class SweepTests(unittest.TestCase):
    def test_report_current(self):
        self.assertEqual(sweep.report(ROOT), (ROOT / "docs/sweep.md").read_text())

    def test_crossings_against_direct_poses(self):
        config = json.loads((ROOT / "fixtures/table15.json").read_text())
        reference = json.loads((ROOT / "fixtures/pick-place.json").read_text())[-1]
        names = config["names"]
        limits = np.array(config["limits_rad"])
        joints, ancestors, points = sweep.geometry(ROOT, names)
        jaw = limits[5, 0] + np.ptp(limits[5]) * reference["opening"]
        q = np.r_[np.deg2rad(reference["degrees"]), jaw]
        home = {k: t[0] for k, t in sweep.poses(joints, q[None]).items()}
        for i, name in enumerate(names):
            with self.subTest(joint=name):
                child = next(link for _, link, _, slot in joints if slot == i)
                moving = [link for link in points if i in ancestors[link]]
                vertices = np.vstack([
                    points[link] @ home[link][:3, :3].T + home[link][:3, 3]
                    for link in moving
                ])
                low, high = limits[i] - q[i]
                minimum, crossings = sweep.clearance(
                    vertices, home[child][:3, 3], home[child][:3, 2], low, high
                )
                # Check 181 uniform angles plus both sides of every interior crossing.
                samples = np.linspace(low, high, 181)
                for interval in crossings:
                    for angle in interval:
                        if low < angle < high:
                            samples = np.r_[samples, angle - 0.0001, angle + 0.0001]
                poses = np.repeat(q[None], len(samples), axis=0)
                poses[:, i] += samples
                transforms = sweep.poses(joints, poses)
                heights = np.full(len(samples), np.inf)
                for link in moving:
                    # Bound memory when transforming the large finger meshes.
                    for start in range(0, len(samples), 8):
                        batch = transforms[link][start:start+8]
                        z = points[link] @ batch[:, 2, :3].T
                        floors = z.min(axis=0) + batch[:, 2, 3]
                        heights[start:start+8] = np.minimum(heights[start:start+8], floors)
                expected = [any(a <= x <= b for a, b in crossings) for x in samples]
                np.testing.assert_array_equal(heights < 0, expected)
                self.assertAlmostEqual(heights.min(), minimum, delta=0.05)


if __name__ == "__main__":
    unittest.main()

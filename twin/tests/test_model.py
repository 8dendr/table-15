"""Offline checks for model preparation and the recorded Table 15 transforms.

Run python3 -m unittest discover -s tests from twin/ after scripts/prepare.py.
Uses no network, camera, controller connection or third-party Python packages.
"""

import json
import math
from pathlib import Path
import statistics
import sys
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import model

ASSETS = ROOT / "model"
TIP = "gripper_frame_link"
ORDER = ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll")


def vector(node, attribute):
    return tuple(map(float, node.get(attribute).split()))


def rotate(v, axis, angle):
    # Right-handed rotation about a single Cartesian axis.
    i, j = (axis + 1) % 3, (axis + 2) % 3
    c, s = math.cos(angle), math.sin(angle)
    result = list(v)
    result[i], result[j] = c * v[i] - s * v[j], s * v[i] + c * v[j]
    return result


def tool_pose(joints, degrees):
    """Walk from tool towards base, independent of the browser scene graph."""
    angles = dict(zip(ORDER, map(math.radians, degrees), strict=True))
    p = (0, 0, 0)
    axes = [(1, 0, 0), (0, 1, 0), (0, 0, 1)]
    link = TIP
    while link != "base_link":
        joint = joints[link]
        origin = joint.find("origin")
        rotations = list(enumerate(vector(origin, "rpy")))
        if joint.get("type") == "revolute":
            if vector(joint.find("axis"), "xyz") != (0, 0, 1):
                raise ValueError("Expected a local +Z axis on this SO-101 assembly")
            rotations.insert(0, (2, angles[joint.get("name")]))
        for axis, angle in rotations:
            p = rotate(p, axis, angle)
            axes = [rotate(a, axis, angle) for a in axes]
        p = tuple(a + b for a, b in zip(p, vector(origin, "xyz"), strict=True))
        link = joint.find("parent").get("link")
    return [1000 * x for x in p], axes


def quaternion_axes(xyzw):
    """Columns of the rotation matrix for RUA's rounded quaternion."""
    norm = math.hypot(*xyzw)
    x, y, z, w = (v / norm for v in xyzw)
    return [
        (1 - 2*(y*y + z*z), 2*(x*y + z*w), 2*(x*z - y*w)),
        (2*(x*y - z*w), 1 - 2*(x*x + z*z), 2*(y*z + x*w)),
        (2*(x*z + y*w), 2*(y*z - x*w), 1 - 2*(x*x + y*y)),
    ]


class ModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (ASSETS / model.URDF).is_file():
            raise FileNotFoundError("Run python3 scripts/prepare.py first")
        cls.robot = ET.parse(ASSETS / model.URDF)
        cls.joints = {j.find("child").get("link"): j for j in cls.robot.findall("joint")}

    def test_asset_coverage(self):
        meshes = {mesh.get("filename") for mesh in self.robot.findall(".//mesh")}
        self.assertEqual(len(meshes), 16)
        self.assertEqual(
            meshes | {model.URDF, "robot-assemblies.toml", "LICENSE.txt", "SOFT_GRIPPER_NOTICE.txt"},
            set(model.CHECKSUMS),
        )
        for name in model.CHECKSUMS:
            with self.subTest(name=name):
                self.assertTrue(model.verified((ASSETS / name).read_bytes(), name))
        self.assertEqual(len(self.joints), 9)
        self.assertEqual(self.joints[TIP].get("type"), "fixed")
        self.assertEqual(self.joints["wrist_camera_board_link"].get("type"), "fixed")
        self.assertEqual(
            {j.get("name") for j in self.joints.values() if j.get("type") == "revolute"},
            {*ORDER, "gripper"},
        )

    def test_repair_and_reject_corrupt_source(self):
        with TemporaryDirectory() as folder:
            cache = Path(folder)
            urdf = model.prepare(cache, ASSETS)
            expected = (ASSETS / model.URDF).read_bytes()
            self.assertEqual(urdf.read_bytes(), expected)
            urdf.write_bytes(b"corrupt")
            dest = cache / "new"
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                model.prepare(dest, cache)
            self.assertEqual(list(dest.iterdir()), [])
            self.assertEqual(model.prepare(cache, ASSETS).read_bytes(), expected)

    def test_poses_from_rua(self):
        samples = json.loads((ROOT / "fixtures/pick-place.json").read_text())
        self.assertEqual(len(samples), 23)
        residuals = []
        for sample in samples:
            with self.subTest(pose=sample["label"]):
                p, axes = tool_pose(self.joints, sample["degrees"])
                error = math.dist(p, sample["mm"])
                residuals.append(error)
                # CLI joint angles and positions are rounded to one decimal.
                self.assertLess(error, 0.5, "position mismatch in mm")
                expected = quaternion_axes(sample["xyzw"])
                trace = sum(a*b for row, ref in zip(axes, expected) for a, b in zip(row, ref))
                angular_error = math.degrees(math.acos(max(-1, min(1, (trace - 1) / 2))))
                self.assertLess(angular_error, 0.15, "rotation mismatch in degrees")
        self.assertAlmostEqual(statistics.median(residuals), 0.216, places=3)
        self.assertAlmostEqual(max(residuals), 0.351, places=3)


if __name__ == "__main__":
    unittest.main()

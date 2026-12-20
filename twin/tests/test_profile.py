"""Test profile reconstruction without accessing the robot or keeping raw job records."""

from importlib.util import module_from_spec, spec_from_file_location
import json
import math
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = spec_from_file_location("twin_profile", ROOT / "scripts" / "profile.py")
profile = module_from_spec(SPEC)
SPEC.loader.exec_module(profile)
PAIRS = [(0.29, 0.472600564911743), (0.1, 0.06456167533416263),
         (0.024, -0.0986538804968696), (0.121, 0.10966071049800048)]


def job(u, angle):
    request = dict(kind="gripper", gripper_opening=u)
    record = dict(command=dict(kind="gripper", target_angle_radians=angle))
    return dict(arms=["private"], phase=dict(state="completed"),
                requested_steps=[dict(arms=dict(private=request))],
                steps=[[dict(arm="private", record=record)]])


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads((ROOT / "fixtures/table15.json").read_text())
        self.target = dict(control_mode="planned_ik", has_gripper=True, joint_count=5,
                           joint_limits=self.fixture["limits_rad"][:5], controller_group="private")
        self.artifact = dict(targets=dict(private=self.target), compiler_version="0.3.0")
        self.records = [job(*p) for p in PAIRS]

    def test_anonymous_round_trip(self):
        result = profile.convert(self.artifact, self.records, table=15)
        self.assertEqual(result, self.fixture)
        self.assertNotIn("private", json.dumps(result))
        self.assertEqual([round((b-a) * 4096/math.tau) for a, b in result["limits_rad"]],
                         [2443, 2391, 2194, 2311, 3799, 1400])

    def test_inconsistent_or_insufficient_pairs(self):
        for records in (self.records[:2], self.records + [job(0.5, 0.1)],
                        self.records + [job(-0.1, 0)], [job(0.1, 0)] * 4):
            with self.assertRaises(ValueError):
                profile.convert(self.artifact, records)

    def test_ignore_invalid_history(self):
        self.records[1]["steps"][0][0]["arm"] = "other"
        with self.assertRaises(ValueError):
            profile.convert(self.artifact, self.records)
        with self.assertRaises(ValueError):
            profile.convert(self.artifact, [job(0.3, math.nan), *self.records[2:]])

    def test_invalid_limits(self):
        for limits in ([0, math.inf], [30, -30], [-20, 20], [True, 1.2]):
            self.target["joint_limits"][0] = limits
            with self.assertRaises(ValueError):
                profile.convert(self.artifact, self.records)


if __name__ == "__main__":
    unittest.main()

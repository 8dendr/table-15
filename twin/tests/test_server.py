"""Offline RUA snapshot and bridge checks."""
import json
import math
import unittest
from unittest.mock import patch

import server


class Snapshot(unittest.TestCase):
    def setUp(self):
        self.now = 2_000_000_000
        self.arm = dict(measured_joints=[0, -1.84, 0, 1, -1], gripper_opening=.25,
                        sampled_unix_nano=str(self.now), tool=dict(position=[.3, -.2, .1]),
                        mode="holding", last_command={"id": "private"})
        self.state = dict(arms=[self.arm], joint_names=server.NAMES[:5],
                          description="SO-101 with TPU fingers")

    def test_radians_units_and_fields(self):
        body = server.decode(self.state, self.now)
        self.assertEqual(body["q"][1], -1.84)
        self.assertEqual(body["mm"], [300., -200., 100.])
        self.assertEqual(body["opening"], .25)
        self.assertNotIn("private", json.dumps(body))
        self.arm["interlocks"] = ["example"]
        self.assertTrue(server.decode(self.state, self.now)["fault"])

    def test_bad_feedback(self):
        for bad in (dict(measured_joints=[0]*6), dict(gripper_opening=math.nan),
                    dict(sampled_unix_nano="1"), dict(base_pose=[0, 0, 0]),
                    dict(sampled_unix_nano=str(self.now+2_000_000_000))):
            with self.assertRaises(ValueError):
                server.decode(dict(self.state, arms=[dict(self.arm, **bad)]), self.now)
        with self.assertRaises(ValueError):
            server.decode(dict(self.state, arms=[self.arm, self.arm]), self.now)

    @patch("server.subprocess.run")
    def test_offline_never_calls_robot(self, runner):
        self.assertIn("error", server.Feedback(None).get())
        runner.assert_not_called()

    @patch("server.time.time_ns", return_value=2_000_000_000)
    @patch("server.subprocess.run")
    def test_poll_cache_read_only(self, runner, clock):
        runner.return_value.stdout = json.dumps(self.state)
        reader = server.Feedback("test")
        self.assertEqual(reader.get()["mode"], "holding")
        self.assertEqual(reader.get()["opening"], .25)
        runner.assert_called_once()
        self.assertEqual(runner.call_args.args[0], ["rua", "state", "--raw", "--robot", "test"])

    def test_model(self):
        rig = server.parse_model()
        moving = sorted((j["index"], j["name"]) for j in rig["joints"] if "index" in j)
        self.assertEqual([n for _, n in moving], server.NAMES)
        self.assertIn("gripper_frame_link", rig["links"])
        self.assertIn("wrist_camera_board_link", rig["links"])

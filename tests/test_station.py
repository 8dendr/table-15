"""Fake fixtures exercise the production station logic without a motor connection."""

import asyncio
import unittest
from importlib.util import find_spec
from unittest.mock import AsyncMock

from scout.planner import Pause
from scout.setup import template, validate


def test_fixture():
    c = template()
    # Exercise compatibility with pre-existing operator files using fake hardware.
    del c["calibration_source"]
    c["rua"]["robot_id"] = "00000000-0000-0000-0000-000000000001"
    c.update(
        calibrated=True,
        setup="synthetic",
        layout={"blue": [180, 40, 0], "red": [180, 0, 0], "black": [180, -40, 0]},
        buffer=[180, 85, 0],
        output=[180, -85, 0],
        clearance_size_mm=[120, 32],
    )
    c["rua"].update(required_cameras=["top"], bounds_mm=[[50, 400], [-150, 150], [5, 150]])
    c["vision"]["camera"] = "top"
    c["motion"].update(
        inspection=[70, 0, 80, 0],
        pick_z=15,
        open=0.85,
        pen_grip=0.25,
        jaw_offset_deg=90,
        zones={
            "tray": [111, -57, 245, 57],
            "buffer": [111, 65, 245, 110],
            "output": [111, -110, 245, -65],
        },
    )
    p = c["box"]["primitives"][0]
    p.update(
        handle=[328, -65],
        grasp=[320, -65, 50],
        release=[320, 69, 40],
        lift_z=85,
        yaw_deg=0,
        grip=0.4,
    )
    c["box"].update(id="test", base=[369, -93], park=[328, 69], inside_mm=[260, -107, 388, -27])
    return c


@unittest.skipUnless(find_spec("cv2"), "install requirements-vision.txt")
class StationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.cfg = test_fixture()
        self.s = validate(self.cfg)
        self.s.rua = AsyncMock()
        self.s.vision = AsyncMock()
        self.s.rua.tool.return_value = (70, 0, 80, 0, 0.85)
        self.primitive = self.cfg["box"]["primitives"][0]

    def test_overlap(self):
        self.cfg["motion"]["zones"]["supply"] = [300, 45, 380, 95]
        with self.assertRaises(Pause):
            validate(self.cfg)

    def test_no_calibration(self):
        self.cfg["calibrated"] = False
        with self.assertRaises(Pause):
            validate(self.cfg)

    async def test_grip_verification(self):
        self.s.rua.armed = True
        self.s.vision.verify_held.return_value = False
        self.s.rua.tool.return_value = (70, 0, 80, 0, 0.25)
        with self.assertRaises(Pause):
            await self.s.scan("blue")

    async def test_wrong_station_pose(self):
        self.s.rua.tool.return_value = (120, 0, 80, 0, 0.85)
        with self.assertRaises(Pause):
            await self.s.arm()
        self.s.rua.arm.assert_not_awaited()

    async def test_unverified_lift_never_translates(self):
        self.s.vision.verify_lift.return_value = False
        with self.assertRaises(Pause):
            await self.s.open_box(self.primitive, lambda: True)
        for step in self.s.rua.move.await_args_list:
            self.assertEqual(step.args[:2], (320, -65))
        self.s.rua.grip.assert_awaited_once()

    async def test_lid_operator(self):
        del self.cfg["vision"]["box"]["lift"]
        self.cfg["box"]["operator_lift_check"] = True
        self.s.validate()
        task = asyncio.create_task(self.s.open_box(self.primitive, lambda: True))
        async with asyncio.timeout(1):
            while self.s.lift_check is None:
                await asyncio.sleep(0)
        self.s.confirm_lift()
        self.assertTrue(await task)
        self.assertEqual(self.s.rua.grip.await_count, 2)
        self.assertEqual(self.s.rua.move.await_args.args, (70, 0, 80, 0))

    async def test_no_descent_after_correction(self):
        self.s.rua.tool.return_value = (180, 40, 80, -90, 0.85)
        current = True

        async def new_request(*pose):
            nonlocal current
            current = False

        self.s.rua.move.side_effect = new_request
        ok = await self.s.pick("blue", [180, 40, 0], lambda: current)
        self.assertFalse(ok)
        self.s.rua.grip.assert_not_awaited()
        for step in self.s.rua.move.await_args_list:
            self.assertEqual(step.args[2], 80)

    async def test_outside_zone(self):
        with self.assertRaises(Pause):
            await self.s.pick("blue", [113, 40, 0], lambda: True)
        self.s.rua.move.assert_not_awaited()

    async def test_both_ends_previewed_without_motion(self):
        await self.s.preflight("red", [180, 0, 0], [180, -85, 0], lambda: True)
        self.assertEqual(self.s.rua.move.await_count, 4)
        for step in self.s.rua.move.await_args_list:
            self.assertEqual(step.kwargs, {"preview_only": True})
        self.s.rua.grip.assert_not_awaited()

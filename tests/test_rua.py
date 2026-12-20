"""No requests leave this process. The optional SDK validates real request types."""

import asyncio
import importlib.util
import os
import sys
import time
import unittest
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, patch

from scout.rua import Rua


class LocalGuards(unittest.IsolatedAsyncioTestCase):
    async def test_no_calibration_no_arm(self):
        adapter = Rua({"bounds_mm": [[None, None]] * 3})
        with self.assertRaisesRegex(RuntimeError, "Calibrate"):
            await adapter.arm()
        self.assertFalse(adapter.armed)

    async def test_camera_freshness(self):
        adapter = Rua({})
        frame = Obj(jpeg=b"\xff\xd8test", captured_at_unix_ns=time.time_ns())
        adapter.client = Obj(camera_jpeg=AsyncMock(return_value=frame))
        self.assertEqual(await adapter.snapshot("overhead"), frame.jpeg)
        with self.assertRaisesRegex(RuntimeError, "Repeated"):
            await adapter.snapshot("overhead")
        updated = Obj(jpeg=b"\xff\xd8new", captured_at_unix_ns=time.time_ns())
        adapter.client.camera_jpeg = AsyncMock(side_effect=[frame, updated, frame])
        self.assertEqual(await adapter.snapshot("overhead"), updated.jpeg)
        frame.captured_at_unix_ns = None
        with self.assertRaisesRegex(RuntimeError, "stale"):
            await adapter.snapshot("overhead")


@unittest.skipUnless(
    sys.version_info >= (3, 14) and importlib.util.find_spec("hebbian_rua"),
    "install requirements-rua.txt on Python 3.14+",
)
class TestCloud(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import hebbian_rua
        from hebbian_rua.client.contract.server_api import UnixNanos

        uid = "00000000-0000-0000-0000-000000000001"
        self.adapter = Rua(
            {
                "robot_id": uid,
                "arm_name": "arm",
                "required_cameras": ["top"],
                "bounds_mm": [[100, 200], [-50, 50], [80, 120]],
            }
        )
        self.robot = Obj(
            id=uid,
            readiness="ready",
            can_control=True,
            reservation="available",
            arms=[Obj(feedback_fresh=True)],
            cameras=[Obj(name="top", available=True)],
        )
        self.state = Obj(
            mode="holding",
            measured_joints=[0.2] * 5,
            interlocks=[],
            fault=None,
            active_trip=None,
            active_command=None,
            recovery_issue=None,
            revision=17,
            controller="ik",
            gripper_opening=0.45,
            tool=Obj(
                position=[0.15, 0, 0.1], orientation=Obj(jaw_yaw_radians=0, radians_from_down=0)
            ),
        )

        async def state():
            self.state.sampled_unix_nano = UnixNanos(str(time.time_ns()))
            return self.state

        async def preview(poses):
            pose = poses[0].pose
            self.assertEqual(pose.orientation.approach, "down")
            self.assertEqual(pose.position, [0.15, 0.0, 0.1])
            outcome = Obj(kind="projected", within_tolerance=True, pose=pose)
            answer = Obj(status="projected", projection=Obj(outcome=outcome))
            return Obj(results=[Obj(id=poses[0].id, answer=answer)])

        async def submit(steps, expected_revision, purpose):
            self.assertEqual(expected_revision, 17)
            [step] = steps
            self.assertLess(step.max_joint_speed, 0.18)
            completion = Obj(
                outcome="completed",
                gripper=Obj(kind="reached"),
                finished_unix_nano=str(time.time_ns()),
            )
            command = Obj(kind=step.kind, pose_limited=None, path_limited=None)
            record = Obj(command=command, phase=Obj(kind="finished", completion=completion))
            result = Obj(phase=Obj(state="completed"), steps=[[Obj(arm="arm", record=record)]])
            return Obj(id="mock", wait=AsyncMock(return_value=result))

        self.device = Obj(
            state=state,
            preview_poses=preview,
            start_job=AsyncMock(side_effect=submit),
            stop=AsyncMock(return_value=Obj(completed=True)),
        )
        with patch.object(hebbian_rua, "RuaClient", autospec=True) as client:
            self.client = client.return_value
            self.client.resolve_arm_name.return_value = "arm"
            self.client.arm.return_value = self.device
            self.client.list_robots.return_value = [self.robot]
            self.client.get_server_capabilities.return_value = Obj(recording_required=False)
            with patch.dict(
                os.environ,
                RUA_ROBOT=uid,
                RUA_API_URL="https://example.invalid",
                RUA_API_TOKEN="mock",
            ):
                await self.adapter.start()
        self.client.arm.assert_called_once_with("arm", required_cameras=("top",))
        self.client.connect_to_robot.assert_not_called()

    async def asyncTearDown(self):
        await self.adapter.close()

    async def test_read_only_then_supervised(self):
        with self.assertRaisesRegex(RuntimeError, "Disarmed"):
            await self.adapter.move(150, 0, 100, 0)
        await self.adapter.arm()
        self.assertEqual(await self.adapter.tool(), (150, 0, 100, 0, 0.45))
        await self.adapter.move(150, 0, 100, 0)
        self.assertEqual(await self.adapter.grip(0.45), 0.45)
        self.assertEqual(self.device.start_job.await_count, 2)

    async def test_bounds(self):
        await self.adapter.arm()
        with self.assertRaisesRegex(RuntimeError, "bounds"):
            await self.adapter.move(250, 0, 100, 0)
        self.device.start_job.assert_not_awaited()
        self.assertFalse(self.adapter.armed)

    async def test_mandatory_recording_requires_explicit_opt_in(self):
        self.client.get_server_capabilities.return_value.recording_required = True
        with self.assertRaisesRegex(RuntimeError, "requires recording"):
            await self.adapter.arm()
        self.client.connect_to_robot.assert_not_awaited()
        self.adapter.config["record_session"] = True
        await self.adapter.arm()
        self.client.connect_to_robot.assert_awaited_once_with(client="Scout", record=True)
        await self.adapter.close()
        self.client.disconnect_from_robot.assert_awaited_once()

    async def test_reject_disabled_and_stale(self):
        self.robot.arms[0].feedback_fresh = False
        with self.assertRaisesRegex(RuntimeError, "feedback"):
            await self.adapter.arm()
        self.robot.arms[0].feedback_fresh = True
        self.state.mode = "disabled"
        self.robot.readiness = "disabled"
        with self.assertRaisesRegex(RuntimeError, "enable"):
            await self.adapter.arm()
        self.client.connect_to_robot.assert_not_awaited()

    async def test_interlock_changed(self):
        await self.adapter.arm()
        self.state.revision += 1
        with self.assertRaisesRegex(RuntimeError, "revision"):
            await self.adapter.grip(0.45)
        self.device.start_job.assert_not_awaited()

    async def test_stop_racing_preview(self):
        await self.adapter.arm()
        original = self.device.preview_poses

        async def preview(poses):
            await self.adapter.stop()
            return await original(poses)

        self.device.preview_poses = preview
        with self.assertRaisesRegex(RuntimeError, "stopped"):
            await self.adapter.move(150, 0, 100, 0)
        self.device.start_job.assert_not_awaited()
        self.device.stop.assert_awaited_once()

    async def test_stop_racing_admission(self):
        await self.adapter.arm()
        sent, release = asyncio.Event(), asyncio.Event()
        job = Obj(cancel=AsyncMock())

        async def admit(*args, **kwargs):
            sent.set()
            await release.wait()
            return job

        self.device.start_job.side_effect = admit
        task = asyncio.create_task(self.adapter.grip(0.45))
        await asyncio.wait_for(sent.wait(), 1)
        await self.adapter.stop()
        release.set()
        with self.assertRaisesRegex(RuntimeError, "admission"):
            await task
        job.cancel.assert_awaited_once()
        self.assertFalse(self.adapter.armed)

    async def test_obstruction(self):
        await self.adapter.arm()
        with self.assertRaisesRegex(RuntimeError, "obstruction"):
            await self.adapter.grip(0.2)
        self.assertFalse(self.adapter.armed)

    async def test_superseded_before_grip(self):
        await self.adapter.arm()
        self.assertIsNone(await self.adapter.grip(0.45, lambda: False))
        self.device.start_job.assert_not_awaited()
        self.assertTrue(self.adapter.armed)

    async def test_preflight_never_moves(self):
        await self.adapter.arm()
        await self.adapter.move(150, 0, 100, 0, preview_only=True)
        self.device.start_job.assert_not_awaited()

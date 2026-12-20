"""One supervised, already-enabled SO-101. No power or fault-reset commands."""

import asyncio
import math
import os
import time
from contextlib import asynccontextmanager
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from .calibration import EXAMPLE_CAMERA, EXAMPLE_ROBOT
from .errors import StationError


def require(condition, message):
    if not condition:
        raise StationError(message)


def fresh(ns, limit, label):
    require(
        ns is not None and -0.1 <= (time.time_ns() - int(ns)) / 1e9 <= limit,
        f"Missing or stale {label}. Check feedback and clock sync.",
    )


def number(n):
    return type(n) in (int, float) and math.isfinite(n)


class Rua:
    def __init__(self, config: dict):
        self.config = config
        self.armed = False
        self.client = self.device = None
        self._epoch = 0
        self._busy = False
        self._stopping = 0
        self._last_frame = {}
        self._finished_ns = 0
        self._uncertain = False
        self._joined = False
        self._stop_failed = False

    async def start(self):
        """Verify the Cloud UUID and open the read stream. No control session yet."""
        require(
            self.config.get("robot_id") != EXAMPLE_ROBOT
            and EXAMPLE_CAMERA not in self.config.get("required_cameras", []),
            "Example station cannot connect to RUA",
        )
        from hebbian_rua import RuaClient

        require(self.client is None, "RUA already connected")
        url, robot, token = (
            os.environ.get(k, "").strip() for k in ("RUA_API_URL", "RUA_ROBOT", "RUA_API_TOKEN")
        )
        parsed = urlsplit(url)
        require(
            parsed.scheme == "https"
            and parsed.hostname
            and not parsed.username
            and not parsed.query
            and not parsed.fragment
            and token,
            "Set RUA_API_URL to the trusted HTTPS origin and RUA_API_TOKEN privately",
        )
        require(
            robot and robot == self.config["robot_id"] and str(UUID(robot)) == robot,
            "RUA_ROBOT must match the calibrated robot UUID",
        )
        self.name = self.config["arm_name"]
        cameras = self.config["required_cameras"]
        require(
            isinstance(cameras, list) and all(isinstance(c, str) and c for c in cameras),
            "Specify required_cameras in station configuration",
        )
        self.cameras = tuple(cameras)
        self.client = RuaClient(url, robot=robot, bearer_token=token)
        try:
            async with asyncio.timeout(12):
                await self.client.connect()
                name = await self.client.resolve_arm_name(self.name)
                require(name == self.name, "Wrong arm")
                self.device = self.client.arm(name, required_cameras=self.cameras)
        except BaseException:
            await self.close()
            raise

    async def snapshot(self, camera: str) -> bytes:
        """Require a new timestamped image, including after the previous movement."""
        async with asyncio.timeout(4):
            # A live camera can still be publishing its last pre-motion frame.
            # Wait briefly for a newer one without accepting the old observation.
            for attempt in range(5):
                if attempt:
                    await asyncio.sleep(0.08)
                frame = await self.client.camera_jpeg(camera)
                stamp = frame.captured_at_unix_ns
                fresh(stamp, 1.5, "camera image")
                if stamp > max(self._last_frame.get(camera, 0), self._finished_ns):
                    break
        require(
            stamp > max(self._last_frame.get(camera, 0), self._finished_ns),
            "Repeated or pre-motion camera frame. Inspect the camera feed.",
        )
        require(frame.jpeg.startswith(b"\xff\xd8"), "Invalid JPEG")
        self._last_frame[camera] = stamp
        return frame.jpeg

    async def _state(self, holding=False):
        async with asyncio.timeout(4):
            s = await self.device.state()
            # An SDK job result can arrive just ahead of the state stream.
            while (
                s.sampled_unix_nano
                and self._finished_ns
                and int(s.sampled_unix_nano.root) < self._finished_ns
            ):
                await asyncio.sleep(0.04)
                s = await self.device.state()
        fresh(s.sampled_unix_nano.root if s.sampled_unix_nano else None, 1, "arm state")
        require(
            s.mode == "holding" or (not holding and s.mode == "disabled"),
            f"Unexpected arm mode {s.mode}. Check the viewer.",
        )
        require(
            not (s.fault or s.interlocks or s.active_trip or s.active_command or s.recovery_issue),
            "RUA fault, interlock or active command",
        )
        require(
            s.measured_joints
            and all(map(number, s.measured_joints))
            and s.tool
            and number(s.gripper_opening)
            and 0 <= s.gripper_opening <= 1,
            "Invalid joint, tool or jaw feedback",
        )
        require(all(map(number, self._pose(s))), "Invalid tool coordinates")
        return s

    @staticmethod
    def _pose(s):
        return (
            *(p * 1000 for p in s.tool.position),
            math.degrees(s.tool.orientation.jaw_yaw_radians),
            s.gripper_opening,
        )

    async def tool(self):
        return self._pose(await self._state(self.armed))

    async def check(self):
        async with asyncio.timeout(6):
            robots = await self.client.list_robots()
        robot = next((r for r in robots if r.id == self.config["robot_id"]), None)
        require(
            robot and robot.readiness in ("ready", "disabled") and robot.reservation == "available",
            "Cloud robot not ready or reserved",
        )
        require(
            len(robot.arms) == 1 and robot.arms[0].feedback_fresh,
            "Expected one arm with fresh Cloud feedback",
        )
        available = {c.name for c in robot.cameras or [] if c.available}
        require(set(self.cameras) <= available, "Required RUA camera unavailable")
        await self._state(self.armed)
        if self.armed:
            require(robot.can_control and robot.readiness == "ready", "Cloud control unavailable")
        return robot

    def _inside(self, xyz):
        require(
            all(number(v) and lo <= v <= hi for v, (lo, hi) in zip(xyz, self.bounds, strict=True)),
            "Pose outside calibrated XYZ bounds",
        )

    async def arm(self):
        """Local authorization only. The venue operator must enable in the viewer."""
        require(
            not self._busy and not self._stopping and not self._uncertain and not self._stop_failed,
            "Wait for stop confirmation or restart after manual reconciliation",
        )
        self.armed = False
        epoch = self._epoch
        bounds = self.config["bounds_mm"]
        require(
            len(bounds) == 3
            and all(
                len(pair) == 2 and all(map(number, pair)) and pair[0] < pair[1] for pair in bounds
            ),
            "Calibrate bounds_mm first",
        )
        self.bounds = tuple(tuple(pair) for pair in bounds)
        speed = self.config.get("max_speed_deg_s", 10)
        require(number(speed) and 0 < speed <= 15, "Use a speed in (0, 15] deg/s")
        self.speed = math.radians(speed)
        robot = await self.check()
        require(
            robot.can_control and robot.readiness == "ready",
            "Operator must verify and enable the arm first",
        )
        record = self.config.get("record_session", False)
        require(type(record) is bool, "record_session must be a boolean")
        async with asyncio.timeout(6):
            capabilities = await self.client.get_server_capabilities()
            require(
                not capabilities.recording_required or record,
                "Cloud requires recording. Ask the operator before enabling record_session.",
            )
            require(self._epoch == epoch, "Stopped during session setup")
            await self.client.connect_to_robot(client="Scout", record=record)
            self._joined = True
        s = await self._state(True)
        require(s.controller == "ik", "Scout requires a planned IK controller")
        self._inside(self._pose(s)[:3])
        require(self._epoch == epoch and not self._stopping, "Stopped during arm check")
        self._revision = s.revision
        self.armed = True

    def _permit(self, epoch, state):
        require(self.armed and self._epoch == epoch, "Scout stopped or disarmed")
        require(
            state.revision == self._revision and state.controller == "ik",
            "Interlock revision or control mode changed. Inspect the station.",
        )
        self._inside(self._pose(state)[:3])

    @asynccontextmanager
    async def _motion(self):
        require(self.armed and not self._busy, "Disarmed or another job is running")
        self._busy = True
        try:
            epoch = self._epoch
            self._permit(epoch, await self._state(True))
            yield epoch
        except BaseException:
            if self.armed:
                await self.stop()
            raise
        finally:
            self._busy = False

    async def _run(self, step, epoch, valid=lambda: True):
        self._permit(epoch, await self._state(True))
        if not valid():
            return None
        # A stop can race server admission. Never retry or replay a submission.
        self._uncertain = True
        async with asyncio.timeout(8):
            job = await self.device.start_job(
                [step], expected_revision=self._revision, purpose=f"Scout supervised {step.kind}"
            )
        if self._epoch != epoch:
            async with asyncio.timeout(3):
                await job.cancel()
            raise RuntimeError("Stopped during admission. Inspect job before restarting.")
        async with asyncio.timeout(45):
            result = await job.wait()
        self._uncertain = False
        require(
            result.phase.state == "completed" and self._epoch == epoch,
            f"RUA job {job.id} interrupted or failed. Inspect the viewer.",
        )
        [[action]] = result.steps
        record = action.record
        require(
            action.arm == self.name
            and record.command.kind == step.kind
            and record.phase.kind == "finished",
            "Unexpected RUA command result",
        )
        done = record.phase.completion
        require(done.outcome == "completed", "RUA command did not complete")
        if step.kind == "move":
            require(
                not (record.command.pose_limited or record.command.path_limited),
                "RUA limited the path or target",
            )
        else:
            require(
                done.gripper and done.gripper.kind == "reached",
                "Missing gripper result or jaws stopped short. Inspect before continuing.",
            )
        self._finished_ns = int(done.finished_unix_nano)
        state = await self._state(True)
        self._permit(epoch, state)
        return state

    async def move(self, x, y, z, yaw, *, preview_only=False):
        """Single downward pose, mm and degrees. Endpoints do not certify path clearance."""
        from hebbian_rua.client.contract.server_api import (
            GraspOrientation,
            JobMove,
            JobPoseGoal,
            NamedApproach,
            PosePreviewCandidate,
            PreviewPose,
        )

        async with self._motion() as epoch:
            self._inside((x, y, z))
            require(number(yaw), "Invalid yaw")
            orientation = GraspOrientation(
                approach=NamedApproach.down, jaw_yaw_radians=math.radians(yaw % 360)
            )
            position = [p / 1000 for p in (x, y, z)]
            preview = PreviewPose(
                position=position, orientation=orientation, max_joint_speed=self.speed
            )
            candidate = PosePreviewCandidate(id=str(uuid4()), pose=preview)
            async with asyncio.timeout(5):
                [reply] = (await self.device.preview_poses([candidate])).results
            require(
                reply.id == candidate.id and reply.answer.status == "projected",
                "Pose preview refused",
            )
            outcome = reply.answer.projection.outcome
            require(
                outcome.kind == "projected" and outcome.within_tolerance,
                "Unreachable or approximate pose",
            )
            projected = [v * 1000 for v in outcome.pose.position]
            self._inside(projected)
            require(math.dist(projected, (x, y, z)) <= 4, "Projected target too far away")
            if preview_only:
                return
            goal = JobPoseGoal(position=position, orientation=orientation)
            s = await self._run(JobMove(goal=goal, max_joint_speed=self.speed), epoch)
            px, py, pz, angle, _ = self._pose(s)
            require(
                math.dist((px, py, pz), (x, y, z)) <= 4
                and abs((angle - yaw + 180) % 360 - 180) <= 5
                and s.tool.orientation.radians_from_down <= math.radians(5),
                "Measured tool pose missed the target",
            )

    async def grip(self, opening: float, valid=lambda: True) -> float | None:
        from hebbian_rua.client.contract.server_api import JobGripper

        async with self._motion() as epoch:
            require(number(opening) and 0 <= opening <= 1, "Invalid opening")
            step = JobGripper(gripper_opening=opening, max_joint_speed=self.speed)
            s = await self._run(step, epoch, valid)
            if s is None:
                return None
            require(abs(s.gripper_opening - opening) <= 0.05, "Unexpected gripper obstruction")
            return s.gripper_opening

    async def stop(self):
        """Invalidate work immediately. Do not release torque or clear faults."""
        self._epoch += 1
        was_active = self.armed or self._busy or self._uncertain
        self.armed = False
        if not was_active or self.device is None:
            return
        self._stopping += 1
        try:
            async with asyncio.timeout(3):
                result = await self.device.stop()
            require(result.completed, "Stop unconfirmed")
        except BaseException as error:
            self._stop_failed = True
            raise StationError(
                "STOP UNCONFIRMED. Use the station emergency procedure now."
            ) from error
        finally:
            self._stopping -= 1

    async def close(self):
        if self.client is not None:
            try:
                if self._busy or self._uncertain:
                    await self.stop()
                if self._joined and not (self._busy or self._uncertain or self._stop_failed):
                    async with asyncio.timeout(4):
                        await self.client.disconnect_from_robot()
            finally:
                self._epoch += 1
                self.armed = False
                self._joined = False
                await self.client.close()
                self.device = self.client = None

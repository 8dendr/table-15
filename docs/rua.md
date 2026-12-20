# Scout on an assigned SO-101

Use only with the station operator, a secured fixture and a physical power cutoff in reach. This is a pen demo. Keep hands and people out of the entire sweep. The output tray must sit clear of people. Scout cannot certify a swept path or detect bystanders.

## 1. Verify your station without motion

Have the host confirm the exact [RUA Cloud](https://github.com/Hebbian-Robotics/rua/blob/main/docs/cloud-quickstart.md) deployment, matching server version, assigned robot UUID, arm name, camera names and viewer. Accept the workspace invite. Use a single, freshly calibrated SO-101 with planned IK. Check the real arm against the viewer with torque off. Resolve any mismatch with the operator.

Use CPython 3.14. The published 0.3.0 SDK imported and passed the offline adapter tests on 3.14.7 and 3.15.3 on Apple Silicon. On 3.13 we encountered a missing NativeInteractiveJob at import. Follow the project's environment setup, then in the same environment install the hardware dependency if needed.

```sh
uv pip install -r requirements-rua.txt
python -m unittest discover -s tests -p test_rua.py -v
rua auth login
rua auth status
rua arms robots
```

Check the returned API origin and UUID in person. Replace the placeholders. Use the origin supplied by sign-in. The SDK requires an explicitly exported token. Use a private shell with tracing off and jq installed. Keep tokens and station captures out of git and screen recordings.

```sh
export RUA_API_URL='https://REPLACE-WITH-HOST-API-ORIGIN'
export RUA_ROBOT='REPLACE-WITH-ROBOT-UUID'
unset RUA_API_TOKEN
RUA_API_TOKEN="$(rua auth token --api-url "$RUA_API_URL" | jq -er '.access_token')" && export RUA_API_TOKEN
rua describe
rua state
rua camera list
```

Refresh the token before each run. Never print the token. Use a complete UUID because an alias may resolve to a different robot later.

## 2. Teach the environment

Follow the [calibration guide](calibration.md) to generate the private worksheet. It already includes the [RUA example](rua.example.json). Enter the same UUID, exact arm name and all indispensable Cloud camera names. For local USB only use an empty list. A local camera has no server-side motion interlock. Maintain continuous human supervision.

Enter measured min/max pairs for world X, Y and Z in mm. Include the verified starting and return poses. Confine the box to known clear space. Never widen limits to hide a refusal. Sync clocks before using the system. The driver rejects arm feedback older than one second, repeated or missing camera timestamps and frames older than 1.5 s. A frame predating the last completed command is also refused. Verify the image is actually live before control. Some camera backends do not send timestamps.

Use the [manual guide](https://github.com/Hebbian-Robotics/rua/blob/main/docs/so101-manual-control.md#controls) with the operator to establish reach, jaw yaw, downward grasp, safe travel heights, jaw widths, clearances and release points for **each** pen. Only use positions and transitions whose complete physical trajectories have been validated. Joint interpolation may sweep outside the volume between endpoints. A preview only checks feasibility against the robot model. Example coordinates are synthetic. After replacing device identities, use `survey` for [read-only camera work](vision.md). Finish the [station checklist](station.md) with measured values and operator verification before declaring the station `measured` and running `python -m scout.setup --check local/station.json`.

## 3. Supervised operation

The operator enables and positions the arm using the viewer, then hands over sole control to Scout. Explicitly authorize Scout only after verifying pose, fresh feed, empty jaws, cutoff and clearance. The driver joins the robot session with recording off by default. An existing session retains its own recording choice. On a server requiring recording, obtain approval and set `rua.record_session` to `true` in the private JSON before starting. A session can expire after 30 minutes idle or network loss. Check the viewer and reconcile the scene with the operator before rearming. [RUA sessions](https://github.com/Hebbian-Robotics/rua/blob/main/docs/sessions.md) It never enables, disables, homes or clears faults.

Each move previews a downward grasp and checks a measured endpoint within 4 mm and 5 degrees. Each job uses the revision from arming, configured camera requirements and speed cap (10°/s by default, 15°/s maximum). The controller may impose tighter limits. Gripper travel must complete with a measured opening within 0.05 of its calibrated target. A stopped-short result is a fault. A closed jaw alone never verifies a grasp. Confirm the visual evidence and simplify the demo if these constraints fail.

**If anything goes wrong**, issue stop and use the venue's emergency procedure immediately when needed. An interrupted voice response or closed terminal cannot guarantee a robot stop. A RUA stop interrupts motion and can leave the arm holding torque. A lost network reply may leave an accepted job running. Scout will not replay an uncertain submission. Check the job in the viewer, reconcile the actual scene and consult the operator before restarting. Closing the SDK does not turn off power.

At shutdown, have the operator check the release point and return path. The viewer's ordinary disable action can open the jaws and travel home. The arm can fall when torque is released. Follow the venue procedure to support and shut it down.

## Validation scope

[Python client](https://github.com/Hebbian-Robotics/rua/tree/main/hebbian_rua/client) and [job contract](https://github.com/Hebbian-Robotics/rua/blob/main/docs/write-your-own-loop.md) checked against the installed wheel. Tests use SDK request models, mocked Cloud responses and no robot. Real camera timestamps, Cloud permissions, tracking tolerances, stop behavior and grasp reliability still require on-site validation.

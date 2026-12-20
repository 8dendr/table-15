# Scout · Table 15 digital twin

A read-only 3D view of the SO-101 with the TPU gripper and wrist camera. Replay two real experiments or inspect a single joint over its configured range. Dragging sliders only changes the local model. The server has no motor controls, never joins a RUA session and runs independently of Scout.

## Quick start

From the repository root, use Python 3.11+ and a browser with WebGL 2.

```sh
cd twin
python3 scripts/prepare.py
python3 server.py
```

Open [the local viewer](http://127.0.0.1:8815/). The preparation script downloads Three.js 0.187.0 and the [pinned Hebbian model](https://github.com/Hebbian-Robotics/so101/tree/cebc667f5c8df182d08f248ce0760b8e4e2e71a0/setup/assets/robot/so101), then checks asset digests. The viewer can replay offline after preparation. Model meshes and vendor files stay in local caches. The optional finger meshes have [unspecified redistribution terms](docs/rendering.md#asset-provenance).

| Mode | What to try |
| --- | --- |
| Replay | Select **Pen pickup & placement** for 23 saved poses, or **Gripper check** for the four observations below. Press Play or scrub the timeline. Time and motion between samples are illustrative. The pale bands on the sliders show the pen run’s observed span. |
| Joint sweep | Press Play to sweep each of six joints separately. Each starts and ends at the recorded Retract pose. Drag any slider to isolate that joint. The table warning applies only to this single-axis simulation with all other joints at Retract. |
| Live | With the assigned RUA UUID set, run the command below. The model displays measured arm angles and maps measured opening to the jaw hinge. Feedback loss freezes the last observation and changes the status. |

### Live observation

Run from `twin/` with the RUA 0.3.0 CLI on PATH. Use the authorized Table 15 account and the UUID assigned by the organizer. See [Scout's setup](../docs/rua.md). No Scout station file or SDK import is required for the twin.

```sh
rua auth status
export RUA_ROBOT='replace-with-assigned-uuid'
python3 server.py --live
```

The only robot subprocess is `rua state --raw --robot <uuid>`. The browser receives a short list of pose fields, never tokens or job history. The server binds to loopback. It expects one TPU arm in base coordinates. The saved profile is specific to this Table 15 setup. It cannot detect a swapped physical arm. Live monitoring does not stop hardware or guarantee frame-by-frame tracking.

### Physical gripper check

The [four raw-precision samples](fixtures/gripper-check.json) were captured separately through RUA while the read-only twin mirrored the robot. The D435 color view and wrist camera showed the jaw moving. The five arm readings stayed unchanged during each opening. The wrist turn also produced small changes in the reported lift and elbow angles.

| Observation | Wrist roll | Gripper opening | RUA tool XYZ (mm) |
| --- | ---: | ---: | --- |
| Initially | −80.05° | 11.71% | 235.4, −106.1, 96.4 |
| Opened | −80.05° | 28.64% | 235.4, −106.1, 96.4 |
| Turned for visibility | −100.62° | 28.64% | 234.7, −106.0, 94.8 |
| Opened wider | −100.62° | 42.07% | 234.7, −106.0, 94.8 |

The tool is a fixed frame on the gripper body. Its position stays constant as the moving jaw opens. The indicator is the normalized encoder reading, not a percentage of linear tip separation.

## What the range means

**The full sweep ran in simulation only.** The five controller limits came from RUA's compile-only metadata. Four existing job receipts determine the jaw mapping. In the simulated shoulder sweep, part of the arm goes 156 mm through the nominal table. The elbow sweep also intersects it. Of 65,536 sampled joint combinations, 15,984 put the tool center below the table. The model omits cables and bystanders. Nothing in this viewer verifies a physical route.

- [Sweep results](docs/sweep.md) give extrema, table crossings and tool arcs. [Profile provenance](docs/control.md) explains servo commands, feedback and guards.
- [Visualization review](docs/rendering.md) explains the coordinate frames and model. The 23 recorded poses match RUA's calculated tool positions within 0.36 mm. Both use the same geometry, so this measures software agreement.
- [Source audit](docs/audit/README.md) indexes 531,928 text lines across two RUA snapshots and the SO-101 driver, counting repeated files per version. The index is automated. The control and rendering reviews trace the relevant public paths in detail. Hosted service internals were unavailable.
- [Hebbian's calibration guide](https://github.com/Hebbian-Robotics/rua/blob/main/docs/so101-calibration.md) calls for a supported arm, stopped server and torque off to record physical travel by hand. The setup tool can write servo registers. No such changes were made here.

## Cameras

The [D435 single-pose fit](vision/estimate/README.md) used 22 depth frames and 22 sequential infrared frames from the initial pose. Median distance to the model on the withheld strip was 3.42 mm. This fit applies only to that view. It gives no independent endpoint calibration. The later color view has different framing. If available locally, pass `--still /path/to/overlay.jpg` for an inspection image. The repository contains no camera imagery.

[Surveyed registration](vision/README.md) provides a separate camera-to-base procedure with held-out landmarks. Keep captures outside Git. Use a separate Python environment for GUI OpenCV if Scout already has the headless package.

[Optional hand landmarks](docs/hands.md) use the built-in Mac webcam. Add `--hands` after installing the dependency and model. This only displays a 2D hand skeleton. No gestures are assigned. Ctrl-C stops the server and camera.

## Verification

After model preparation, run from `twin/`. The mesh and vision tests use NumPy. Playback tests use Node 22.22+.

```sh
python3 -m pip install numpy
python3 -m unittest discover -s tests
python3 -m unittest discover -s vision
python3 scripts/sweep.py --check
node --test tests/motion.test.mjs
```

These commands require no robot connection. [Rebuild the source index](docs/audit/README.md#reproduce-the-scan) separately.

## Deployment

[OpenClaw assessment](docs/openclaw.md) covers a private status assistant and the simpler option of running the viewer directly. The twin has no OpenClaw dependency.

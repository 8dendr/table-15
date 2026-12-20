# Register a fixed D435 to the SO-101

This optional tool measures a rigid transform between the robot's `base_link` and a fixed RealSense depth camera. It reads a frozen image and measured positions. It never sends commands to the arm. The surveyed-landmark workflow has passed synthetic tests. The [single-pose depth fit](estimate/README.md) uses a separate method. The example target positions are fictional.

## Offline test

Run from the `twin/` folder in a Python 3.10+ environment.

```sh
python -m pip install numpy
python -m unittest discover -s vision -v
```

## Survey and register

1. Fix the camera and robot base in place. With the workspace secured, survey matte target centers relative to the actual `base_link` axes in millimetres. Use the [example](targets.example.json) as a template for `targets.json` and replace every coordinate. Spread six or more fit targets around the working volume on at least two heights. Reserve at least three other non-collinear targets to check the solution. Elevate some on measured blocks. Include the target surface thickness. Remove the blocks before operating the arm.
2. Install a GUI build of `opencv-python` and a compatible RealSense SDK Python binding providing `pyrealsense2`. Close other camera viewers. The SDK needs access to both depth and IR devices. A monochrome AVFoundation preview alone lacks depth data.
3. Run the commands below, using new local output names on each run. Click each named center in the frozen image. Backspace undoes one point, Esc cancels and Enter saves. A rejected click needs a better depth patch. If the mark is occluded, cancel and correct the setup. Avoid moving a click away from its surveyed position.

```sh
python vision/calibrate.py capture targets.json observations.json
python vision/calibrate.py fit observations.json registration.json
```

Capture checks the native 640×480 rectified left IR and depth profiles, matching viewpoints, timestamps and intrinsics. It takes the median axial depth from a 5×5 patch with at least 20 valid pixels. The accepted 10th-to-90th percentile spread is at most 8 mm. The center must have valid depth within 5 mm of the median. The JSON contains coordinates and profile data only. The image stays in memory. See [RealSense projection conventions](https://github.com/realsenseai/librealsense/wiki/Projection-in-RealSense-SDK-2.0) and [left IR alignment](https://dev.realsenseai.com/docs/tuning-depth-cameras-for-best-performance/).

For offline replay, the observations file adds `source` (`D435` or `synthetic`), `intrinsics` (`fx, fy, ppx, ppy, width, height`) and `captured_unix_nano` to the top level of the targets file. Each point adds `pixel` as [u,v] in the original image and `depth_mm` as a scalar. A resized, mirrored or RGB pixel cannot be substituted.

The fit deprojects each point, uses SVD to solve for rotation and translation on the fit subset and checks the reserved subset independently. All points count. Either group exceeding 5 mm RMS, 10 mm maximum, 3 px RMS or 6 px maximum prevents a result from being written. These are project acceptance thresholds. Registration accuracy depends on the survey, camera position and scene. Repeat after any change in mount, profile or base alignment.

The output matrices are nested rows. Multiply `camera_from_base_mm` by a column [x,y,z,1] in robot millimetres. In the camera frame positive x points right, positive y down and positive z forward. `base_from_camera_mm` is the inverse. `fit` and `holdout` report counts and residuals.

## Check stationary observations

For a fixed marker on a rigid part of the tool, measure the marker center's offset from the tool center point in **tool coordinates**. Keep that offset fixed. At each already stationary pose, save one fresh RUA state arm entry under `arm` and put the measured three-vector under `offset_mm` in the same JSON object. The arm entry needs `measured_joints_degrees`, `gripper_opening`, `tool.position_mm`, `tool.quaternion` in XYZW order, `mode`, `interlocks` and `sampled_unix_nano`. For example, with a single arm selected and the surveyed vector stored as JSON in `offset.json`, this reads its state once.

```sh
rua state | jq -e --slurpfile offset offset.json \
  'select(.arms | length == 1) | {arm: .arms[0], offset_mm: $offset[0]}' > still.json
python vision/calibrate.py capture still.json pose-01.json
python vision/calibrate.py verify registration.json pose-*.json
```

Click the marker center. Keep the arm stationary throughout capture. The 20-second timestamp check rejects stale snapshots and requires synchronized clocks. It cannot establish that the pose stayed fixed. Verification compares predicted and observed marker locations and applies the same residual thresholds as registration. It also reports the telemetry minima and maxima of the accepted samples only, with five joints in RUA order and gripper opening as a fraction.

A single marker checks position. It cannot identify all joint angles, validate jaw travel, establish hardware stops or certify collision clearance. The observed span may cover only a small part of the motion range. The transform and observations do not modify servo calibration.

## Rehearse without a camera

From the **repository root**, use Python 3.10+ with NumPy installed.

```sh
python twin/vision/rehearse.py
python -m unittest discover -s twin/vision -v
```

The [synthetic observations](observations.synthetic.json) pair each [example target](targets.example.json) with a pixel and axial depth. Imagine a downward-facing camera at `[215, 0, 600]` mm in base coordinates. Its image axes follow base +X and −Y. The fictional rectified 640×480 profile uses 384 px focal lengths and principal point `[320, 240]`. We round projections to whole pixels and add a repeating 0, +1, −1 mm depth error to A through I.

A–F determine the transform. G–I independently check it. Expect **0.971 mm fit RMS** and **1.204 mm holdout RMS**. The tests also corrupt I by 25 mm and check that the fit fails. These numbers describe only this simulation.

The rehearsal requires `source=synthetic` and a zero capture timestamp. It prints residuals, discards transforms and writes no registration. Verification rejects mixing synthetic and D435 sources. For a physical setup, start with a fresh survey and capture as described above. Keep the example separate from station files.

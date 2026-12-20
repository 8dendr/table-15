# Optional D435 depth check

Use this standalone diagnostic during setup with the arm turned off and the scene stationary. It reports depth along the camera's optical axis for two manually selected surfaces. It never imports the controller, issues commands, saves frames or changes calibration. Scout does not consume its results. The automatic lid check in [vision.md](vision.md) uses a separate colour view.

## Where to run

A directly attached RealSense D435 and the optional Python binding are required. The [RealSense Python package](https://pypi.org/project/pyrealsense2/2.59.2.11152/#files) offers native wheels for 64-bit Windows and x86-64 Linux, including CPython 3.14. This release lists no macOS wheel. Use a teammate's compatible computer if needed. A USB RGB stream alone or a RUA JPEG cannot provide the raw depth frames this script needs.

Use a standalone Python environment on the computer hosting the camera. Run from the repository root.

```sh
python -m pip install --only-binary=:all: pyrealsense2==2.59.2.11152
python -m scout.depth --help
```

## Choose and inspect two patches

1. Fix the camera above the bench and point it as close to perpendicular as possible. Use a raw 640 × 480, 30 fps depth preview in RealSense Viewer. Disable alignment and post-processing. Use depth pixel coordinates measured from the top left. RGB, RUA and rectified tabletop coordinates all differ from these.
2. Select two small flat patches on the bare bench and lid top. Avoid edges, fingers, shadows, the handle and reflective stickers. Close Viewer and any camera clients before opening the device here. If other RealSense devices are attached, select the intended one with `--serial`.
3. Replace the example centres below with your own. The default square width is 11 pixels.

```sh
python -m scout.depth --bench 160 300 --lid 410 230 --size 11
```

The script uses [RealSense's per-pixel depth API](https://github.com/realsenseai/librealsense/blob/master/wrappers/python/examples/python-tutorial-1-depth.py), discards ten warmup frames and measures fifteen distinct frames. Each patch needs at least 80% valid depth samples and a 10th–90th percentile spread no wider than 12 mm. A patch whose median shifts more than 8 mm over the window also fails. These are filters for this demo. They cannot establish measurement accuracy.

A positive bench-minus-lid result means the lid appeared closer to the camera. Depth difference approximates height only with a level bench and camera axis perpendicular to it. Tilt, missing pixels, calibration error, transparent materials or an occluder can all give misleading results. Independently measure actual fixture height and clearances with the operator. Never copy a depth reading into a robot waypoint or infer grasp success from it.

The offline tests use synthetic frames. They require no camera.

```sh
python -m unittest discover -s tests -p test_depth.py
```

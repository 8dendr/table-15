# Scout calibration workbook

**All coordinates on this page are fictional.** The example lets you run the perception and planning code on a consistent table even when the hardware team is using the robot. It makes no claim about the actual SO-101 reach, camera placement or jaw settings.

![Synthetic station facing away from the operator. From left to right the near row contains buffer, blue, red, black and output. The far row contains lid parking, supply and toolbox.](assets/station-layout.svg)

## Try the two offline checks

From the repository root, activate the project environment. The camera replay needs OpenCV and NumPy from [requirements-vision.txt](../requirements-vision.txt). No API keys, cameras or robot are used.

```sh
python -m scout.setup --example
python twin/vision/rehearse.py
```

The first command checks the fixture geometry and renders a tabletop with a fixed camera mapping independent of the worksheet. It writes temporary empty images, runs the same [OpenCV scan](../scout/vision.py) as the station and asks the [planner](../scout/planner.py) for one transfer at a time. Each transfer changes the simulated image. A fresh observation must agree with the expected pose before planning continues.

| Observation | Expected next result |
| --- | --- |
| Red on the left, blue in the middle, right empty | Closed lid detected. Black stays hidden. |
| Simulated lid removal | Base remains visible, lid appears in its park and black becomes visible inside. |
| Black goes to the right slot | Red and blue still block each other's targets. |
| Blue goes to the buffer | The middle is free for red. |
| Red goes to the middle | The left slot is free for blue. |
| Blue goes to the left | Final scan verifies blue, red, black in operator order. |

This replay substitutes new images for physical movements. It does not exercise lifting, grip forces or real camera timing. [Regression tests](../tests/test_rehearsal.py) displace a registration dot, inject a wrong pen location and try to end the plan too early. For simulated lid skill reuse, voice corrections and mixed objects, see the [feature guide](capabilities.md).

The second command independently checks a fictional D435 transform. Six landmarks estimate it and three unseen landmarks test it. The expected root-mean-square position errors are 0.971 mm and 1.204 mm respectively. These values describe synthetic rounding and depth perturbations only. The rehearsal discards the transform. See [depth registration](../twin/vision/README.md) for the full example. Never copy a depth pixel into an overhead RGB calibration or assume a side camera faces down.

## Read the example

[Fixture and grasps](fixture.example.json) · [RUA configuration](rua.example.json) · [RGB and side views](vision.example.json) · [D435 observations](../twin/vision/observations.synthetic.json)

The operator faces +X. +Y points to their left. A pen pose is [X, Y, long-axis angle] in millimetres and degrees. A tool pose includes Z before yaw. Zero pen angle runs along +X. A rectangle contains [minimum X, minimum Y, maximum X, maximum Y].

| Assumption | Example | What it means |
| --- | --- | --- |
| Tray | X 180, Y +40 / 0 / −40, angle 0° | Blue left, red middle, black right. Identify physical left with a landmark. |
| Buffer and delivery | [180, 85, 0] and [180, −85, 0] | Only the buffer is available for sorting. Keep delivery separate from all lid handling. |
| Supply | [324, 2, 0] inside [260, −24, 388, 30] | A test point in a reserved off-tray area. The planner uses actual observations. |
| Pen and clearance | 98–116 × 8–15 mm, padded to 120 × 32 mm | All corners must fit. A 40 mm slot pitch leaves 8 mm between padded rectangles. |
| Placement | 5 mm and 6° | Both centre distance and angle must match. Rotating a pen by 180° preserves its axis. |
| Inspection | [70, 0, 80, 0] | The tool leaves the work rectangle. Its inspection image patch is independently measured at height. |
| Pen grasp | Z 15 mm, jaw offset 90°, open 0.85, grip 0.25 | Openings are fractions. The 10 mm vertical increment is a planning parameter. |
| Example limits | X 50–400, Y −150–150, Z 5–150 mm | A box for rejecting out-of-range targets. It cannot predict joint reach or collisions. |
| Eraser | 30–55 × 12–25 mm, height 10 mm | The profile stays disabled. Real handling requires [approval and measured geometry](candidates.md). |

For the synthetic 800 × 640 overhead image, u = 2X − 160 and v = 310 − 2Y. The blue target at [180, 40] appears at pixel [200, 230]. The black target appears at [200, 390]. Operator-left is therefore **up** in this raw image. Four yellow corners establish the transformation. The fifth dot checks it independently. The camera guide explains how to capture new [empty references](vision.md) and check the gripper patch.

The example lift-off lid uses a green base marker at [369, −93], a magenta handle at [328, −65] and a cyan interior marker at [363, −37]. The handle moves to [328, 69] in its own parking area. The example tool centres differ from the marker by 8 mm along X. Grasp Z 50, lift Z 85 and release Z 40 are separate assumed heights. A side view checks the base and separation before lateral travel. Read the [lid procedure and recovery rules](station.md) before considering a physical setup. A cached method still requires verification on each use.

## Prepare a private station with the operator

```sh
python -m scout.setup
python -m scout.setup --review local/station.json
```

Generation combines the three station JSON files, refuses to overwrite existing work and leaves the private file ignored by Git. The review lists entire groups identical to the synthetic example. Editing one field can make a group disappear. Review every value, including the camera source, speed, grip, lighting, object size and paths.

1. **Synthetic** is the starting point. Both the station and camera CLI refuse the generated example. The all-zero robot UUID and example camera are reserved. Changing only the calibration flag cannot enable it.
2. **Survey** is for read-only captures. Follow the [RUA guide](rua.md) to identify the actual device and feed. Replace the identities, set `calibration_source` to `survey` and leave `calibrated` false. Collect fresh landmarks, empty images and inspection measurements using the [camera procedure](vision.md). A wrist feed cannot substitute for a calibrated overhead view.
3. **Measured** applies only after the operator replaces the assumed values and verifies the [station checklist](station.md). Assign a unique setup and box ID. Remove both box sections for a tray-only station. Keep untested object profiles disabled. After verification, set `calibration_source` to `measured` and `calibrated` to true. Run `python -m scout.setup --check local/station.json` offline. If a group still matches the example, stop and recheck the survey. Never adjust a measurement to force acceptance.
4. **Physical commissioning** remains separate. Passing a worksheet check does not validate a route, enable motors or grant motion control. Follow the operator's [SO-101 manual](https://github.com/Hebbian-Robotics/rua/blob/main/docs/so101-manual-control.md) and [station recovery guide](station.md). Recheck after moving a camera, changing a prop, remounting the arm or shifting a fixture.

Existing private worksheets without `calibration_source` retain the earlier calibration flag requirement. The new group comparison is automatic for the new format. Keep credentials, real station files, camera captures and databases private.

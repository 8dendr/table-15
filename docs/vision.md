# Calibrate the overhead view

Scout looks for separated, uniformly coloured pens on a fixed light-coloured mat. Supply, buffer, pickup, output and tray slots must be visible together. Use one capped pen per colour. Match the pen barrels to the colour labels, for example with a full sleeve of matte tape. Configure blue on the operator's left, red in the middle and black on the right when teaching the tray. A camera image may be rotated relative to the operator.

The [calibration worksheet](calibration.md) includes [synthetic test geometry](vision.example.json). Use `python -m scout.setup --example` to rehearse offline. The camera CLI rejects `calibration_source` set to `synthetic`. Keep pictures and station files in `local/` and motion disabled throughout camera setup.

## 1. Select a camera

Use Python 3.14 and run from the repository root.

```sh
python -m pip install -r requirements-vision.txt
python -m scout.setup
```

Use the existing `local/station.json` if already created. In that private file, replace the example camera identities, including the side device if used. For Cloud, also replace the [RUA identifiers](rua.md). Then set `calibration_source` to `survey` and leave `calibrated` false for read-only captures and scans.

* With `source` set to `rua`, use a camera name from `rua camera list`, install the RUA dependencies and supply the Cloud environment and `rua` configuration. Include the overhead camera in `rua.required_cameras`.
* With `source` set to `usb`, set `camera` to an integer device index. Confirm the actual device index on this computer. The process opens that camera briefly and discards warmup frames each time. Grant local permission when prompted. If the operating system exposes a D435 RGB stream through OpenCV, choose the colour device. This code uses no depth or IR data. Check the survey visually. Use a separate side camera or the RUA feed when the device is busy.

Capture a frame before measuring the view.

```sh
python -m scout.vision local/station.json --capture local/survey.png
```

Check focus, reflections, field of view and image size. Record `image_px` as [width, height] in original pixels. A rigid mount and stable diffuse light matter. Keep the robot and its shadow outside the workspace at the inspection pose. Use a designated operator to verify camera freshness before any real work.

## 2. Map the table to robot millimetres

1. Place four small, flat yellow dots around the workspace in a rectangle, then one or more independent check dots along the edge. Keep all the dots visible. Each should have an image radius of roughly 3–9 pixels. Leave a margin of at least 12 pixels around each. The dots must stay stationary.
2. Capture another survey under a new filename. Read dot centres at full resolution with an image viewer. Image coordinates start at the upper left, with v increasing downwards. Measure corresponding table coordinates using the station's confirmed RUA world frame and a physical template or previously surveyed points.
3. In `markers`, enter each dot as [u_px, v_px, x_mm, y_mm]. List the four corners first, walking around the perimeter, and the extra check points last. `workspace_mm` is [xmin, ymin, xmax, ymax] in that world frame, inside those corners. Include the whole pen at every intended source and target. Only that rectangle is scanned. The rest of the image must be kept clear of other props.
4. Allow space outside the outer dots for a fixed inspection pose. Set `inspection_px` to [left, top, width, height] in raw pixels. Use **the same patch and inspection pose** after pickup and release. Choose a patch just beyond the fingers along the exposed barrel, with a neutral bright backing that remains visible both when the empty jaws are open and when they are closed. Keep fingers and their shadows out. Capture the empty reference with the same backing. `verify_held` requires ≥70% requested colour and <15% each other colour. `verify_empty` requires no pen-coloured pixels and less than the configured contrast difference from the reference at every pixel. Both checks require two fresh frames. Verify each colour and empty jaws with the on-site operator. These optical checks alone cannot establish secure grasp or release.
5. Set `length_mm` and `width_mm` to the measured range of visible pen dimensions. Keep the tolerances narrow. `colors` lists one or more HSV intervals per pen in OpenCV's 8-bit convention. The red hue wraps across zero. The detector requires a pen-sized elongated foreground shape with at least 75% of its filled area matching one colour. `contrast` is a channel difference from the empty scene. Check that all pens and obstacles create visible differences against the actual mat.

The first four dots set the pixel-to-plane transformation. Every check point must project within 1.5 mm of its independently measured position. Every scan also checks for displaced or missing registration dots. Confirm scan positions with measured test points throughout the surface. Depth, shadows, glare, camera distortion and pens above the calibration plane can introduce errors. Use a shallow flush insert in the box and the same pickup plane for every pen. Do not use this model for a deep toolbox, piles, crossing pens or hands in the scene.

## 3. Capture empty references

Use a completely empty station with the same fixtures, lighting and view as a normal scan. Leave no pen or obstacle on the workspace. Capture separate references under the configured `references` paths. Existing files will never be overwritten.

For a tray without a toolbox, omit `vision.box` and run

```sh
python -m scout.vision local/station.json --state absent --capture local/empty.png
```

For a secured box with a removable lid, configure overhead markers before collecting images.

* Give the stationary **base**, the **lid handle centre** and a visible point **inside** the base three distinct colours. Keep the interior marker clear of pens. The interior marker must be hidden while closed and visible while open. Example colours are green, magenta and cyan.
* Set `vision.box.base`, `closed`, `open` and `inside` to the expected apparent [x, y] marker centres in the rectified view. The lid marker must move from its seated position to its parked position. The overhead marker radius must project to 1.5–9 mm. Check for parallax at handle height. Independently calibrate the physical handle grasp and lift waypoints in the station settings.
* Cover the whole lid parking footprint plus clearance with `vision.box.park_mm` [xmin, ymin, xmax, ymax]. This rectangle must contain the parked marker. The closed view checks this area against its empty reference before the lid can be moved. Keep pens and people out of that area. The top-level `box.inside_mm` used by the task controller defines the region where the contents should appear.

```sh
python -m scout.vision local/station.json --state closed --capture local/empty-closed.png
python -m scout.vision local/station.json --state open --capture local/empty-open.png
```

For the second picture, have the operator park the lid while the arm is safely out of operation. Capture the fully open, empty box.

### Independent lift check

A single overhead picture does not measure vertical clearance. For automatic lift verification, configure `vision.box.lift` for a fixed, distinct side camera. The side of the base and lid must have visible marks matching the overhead base and lid colours. Use the operator's fixture or supports to establish seated and independently confirmed raised marker positions, hands clear and arm disabled. Capture two images under different names, for example

```sh
python -m scout.vision local/station.json --side --capture local/side-seated.png
python -m scout.vision local/station.json --side --capture local/side-raised.png
```

Set `base_px`, `seated_px`, `raised_px` to [u, v] in the side image. Markers must appear as 3–18 pixel radius blobs and the two lid positions must differ by over 20 pixels. Include any second RUA camera in the required camera list. A check requires two distinct frames showing a stationary base marker, raised lid mark and no lid mark at the seated point. This only works for the taught fixture. A shifted camera, hidden mark or ambiguous lift requires operator attention. If a second view is unavailable, omit `vision.box.lift` and use supervised manual verification where supported.

## 4. Rehearse without motion

```sh
python -m scout.vision local/station.json
python -m unittest discover -s tests -p test_vision.py -v
```

Scan a known configuration, a shuffle, a pen on the supply mat, an obstructed destination and a blocked parking area. Confirm the coordinates, angles and rejection cases with the operator. Results use [x_mm, y_mm, long_axis_degrees] with angles modulo 180 from world +X toward +Y. The detector does not distinguish cap direction. Unsupported objects yield [x_mm, y_mm, radius_mm] obstacles. Small fragments below 5 square millimetres and objects camouflaged against the background can be missed.

Each scan requires two distinct, consistent frames. The RUA adapter checks provider timestamps. USB checks local capture duration and repeated image content only. The `captured` field is local receipt time. Repeated images, a missing camera, shifted dots, duplicate detected pen colours, an object clipped by the workspace, a changing scene or ambiguous box markers interrupt a scan. An empty result cannot prove there are no obstacles. Visually inspect the actual workspace and robot path before arming.

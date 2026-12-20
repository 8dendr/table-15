# Mixed objects on the same tray

Start with a few **distinct, flat, solid-coloured props** on a neutral mat. A matte orange eraser beside the blue pen is a useful test. Avoid reflective, transparent, sharp, fragile or stacked objects. Space each item so the jaws can clear neighbouring props. Keep the supply, buffer and output in the overhead view. No extra markers on the objects are required.

## Read-only rehearsal

Complete [camera calibration](vision.md) and collect empty references. In your private station file add the following field **inside** `vision`. An empty object `{}` selects the same defaults. Omit the field to keep pen-only detection.

```json
"mixed": {
  "min_area_mm2": 50,
  "min_width_mm": 5,
  "max_length_mm": 180,
  "gap_mm": 5
}
```

With motion disabled, inspect the result from a new filename each time.

```sh
python -m scout.vision local/station.json --annotate local/tags.jpg
```

This reads two frames, prints the scene as JSON and saves only a rectified JPEG of the workspace. It makes no model calls. Check which label points to each object. In this view, world +X points right and +Y points down. Use a nearby pen as a landmark when describing an item. The operator's left and right can differ from the image. Keep the view free of personal information if using the separate model-based identification workflow.

1. Check the original three pen colours and their angles. Existing pen recognition takes priority.
2. Move and rotate the eraser while the station is safe to rearrange. Scan again. A label such as `C1` can now point to a different object. Use a description, never the printed label, as your request.
3. Put two visually similar erasers on the mat. They should be marked invalid. Try a partially covered object and check that the controller asks for help before motion.
4. Rehearse the inspection pose with the operator. The same `inspection_px` patch must see exposed material of the expected colour while held, and the same neutral backing as the reference when empty. If the jaws obscure a short item or two colours are too similar, use a different prop. Confirm release visually.

## What the code measures

For each non-pen foreground blob of at least 5 mm², the detector records its centre, long-axis angle in degrees modulo 180, dimensions in millimetres, area in square millimetres and a compact descriptor. The descriptor contains normalized blue, green and red channel percentiles (50th, 10th and 90th), rectangle fill, convex hull solidity and compactness. These values survive JSON storage. A JPEG is held separately as `vision.annotated_jpeg` only after a stable scan. A failed scan clears that view.

At the detector boundary every candidate, including a rejected one, stays in `unknown` as a circular obstacle. The candidate's `obstacle` field points to the equivalent [x, y, radius] values. Never clear other obstacles when selecting a target. Crowding, a visually similar second candidate, strong concavity, holes, a mixed-colour surface or a size outside the configured bounds makes a candidate ineligible. An invalid candidate still appears in the image. A detector tag or `valid` flag alone does not establish a feasible grasp, material, height, weight or safe path.

`scout.candidates.matches(saved, current)` compares shape and appearance, independent of pose or temporary ID. Require exactly one fresh match in the expected location. A missing or ambiguous match calls for a new observation. `verify_object(candidate)` requires at least 80% of the inspection patch in each of two fresh frames to differ from the reference and resemble the object's median colour. `verify_empty()` checks the reference and pen-colour masks. These are optical checks. Confirm the object's departure and arrival separately.

A single camera cannot reliably distinguish perfectly touching identical items, two indistinguishable objects exchanged between frames, printed imitations, or hidden objects. This detector does not estimate depth or a grasp point for irregular tools. Keep supervision and station motion constraints in effect.

Offline test command

```sh
python -m unittest tests.test_candidates tests.test_vision
```

## Link an object to a tested grasp

The tray can contain previously unseen props. The system can describe them before the operator authorizes any physical handling. The same database retains approved examples across restarts. Each approved name represents one physically distinct item. No part of a GPT response is interpreted as a grasp, dimension, profile or robot instruction.

Configure profiles **before** creating the station database. The [fixture example](fixture.example.json) already includes this top-level field alongside `motion`. These numbers are synthetic. Follow the [calibration guide](calibration.md) and replace each one with supervised measurements. Keep `validated` false until staff have checked the specific object, route, clearances, inspection patch and release.

```json
"profiles": {
  "eraser": {
    "length_mm": [30, 55],
    "width_mm": [12, 25],
    "height_mm": 10,
    "pick_z": 8,
    "grip": 0.3,
    "jaw_offset_deg": 90,
    "validated": false
  }
}
```

* Length and width are tight allowed [min,max] ranges for this flat object. Height is measured manually and cannot be inferred reliably from the top image. The operator must confirm the exact item, pickup plane, mass, material and height have not changed. Use objects with a stable long axis and parallel straight sides. Avoid round objects and any prop resembling a configured pen.
* Teach the grasp and release tool Z in mm, measured normalized opening on the prop and jaw angle offset from the long axis. Use the same plane at the source and destination. Every object's fully padded envelope including fingers must fit the common `clearance_size_mm` and its pickup and output zones. Adjust zones and revalidate the entire fixture if necessary. Verify that the exposed body, even on a short object, actually crosses the same inspection patch.
* Reject visually similar substitutes. Camera appearance cannot prove physical identity, height or material. Do not swap items after approval. Use a new setup and clean database after any significant change.

## Trigger a request

For a full station, enable `vision.mixed`, configure `profiles`, activate the project environment and log in via the [Cloud guide](rua.md). Keep the robot disabled for initial scans. Only run the following command with consent to transmit the rectified view to OpenAI. [Image sharing details](identify.md)

```sh
python -m scout --station local/station.json --share-images
```

1. Type `scan`. Check physical object locations and displayed dimensions. The labels C1, C2 and so on belong to this scan alone.
2. Type `identify the eraser` for a read-only model match. If the object is recognized but has no grasp yet, Scout reports it and pauses. No image is sent by `scan`. Without `--share-images`, identification requests cannot use the real camera.
3. While **disarmed**, scan again and within 60 seconds type `approve C1 eraser` only if C1 is the object whose eraser profile you measured. Approval takes a second scan and checks that the scene has stayed put. A fresh `scan` should show `@eraser`. Repeat with other distinct props and different profile names.
4. Verify locations, reach, paths and stop procedures with the station operator. The operator sets the arm at inspection and enables it in the viewer. Type `arm`. Type `get the eraser` or `get the one beside the blue pen`. Add `--voice` when launching for spoken requests. Use `return` to put it back. A new request returns the outgoing item before locating the replacement. A different target can therefore be ambiguous or missing after a successful return.
5. The controller compares a new scan against the earlier frame and appearance record, checks the padded footprint and verifies colour at inspection, disappearance at pickup and a fresh matching object at delivery. Ambiguity, visual mismatch, a stale request or a blocked return prevents further pickup. A motion fault or uncertain release requires operator recovery. Restore the reference pens and remove mixed props for the full `reconcile` procedure.

On the offline mixed rehearsal the eraser and sponge have simulated prior approval. The fake matcher recognizes those two names and the example blue-pen landmark. It does not measure GPT accuracy. The basic three-colour pen sort uses the original colour and shape rules. Only mixed requests go through this model path.

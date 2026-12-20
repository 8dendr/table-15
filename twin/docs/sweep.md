# Table 15 joint sweeps

**Offline geometry only.** Each row varies exactly one joint between the limits in [table15.json](../fixtures/table15.json). All other axes stay at the final **Retract** sample in [pick-place.json](../fixtures/pick-place.json). A sweep here is a mathematical interval. The endpoints and intervening poses may be physically impossible.

The starting joint vector in degrees is `(28.5, -8.8, 0.5, 81.3, -80.0, 5.8)`. It gives tool XYZ `(235.5, -106.0, 96.5)` mm in the base frame. The gripper angle is estimated from opening 0.1171. The first five limits come from RUA compile metadata. The gripper bounds are inferred from four historical command targets. None were independently measured by the RealSense.

## Table crossings

The plane is Z = 0 mm at the base. The lowest non-base vertex at the reference pose is 16.1 mm above that plane. A negative minimum indicates penetration in the model. Ranges show where any non-base geometry falls below the plane, rounded to two decimals.

| Joint | Minimum | Maximum | Span | Lowest Z (mm) | Below plane |
| --- | ---: | ---: | ---: | ---: | --- |
| shoulder_pan | -106.38° | 108.33° | 214.72° | 16.1 | None |
| shoulder_lift | -106.24° | 103.91° | 210.15° | -156.3 | 20.60° to 103.91° |
| elbow_flex | -102.33° | 90.50° | 192.83° | -7.8 | 47.66° to 62.09°, 70.25° to 90.50° |
| wrist_flex | -104.52° | 98.59° | 203.12° | 16.1 | None |
| wrist_roll | -163.02° | 170.88° | 333.90° | 16.1 | None |
| gripper | -8.61° | 114.44° | 123.05° | 16.1 | None |

The calculation uses all non-base collision STL vertices plus the corners of the nominal wrist camera box. For each vertex downstream of the rotating joint, height has the form `a + b cos(δ) + c sin(δ)`, where δ is the angle relative to the reference. The analysis checks endpoints, interior minima and the union of below-plane intervals analytically. No controller leeway is applied.

## Paths in millimetres

The tool follows a circular arc about the chosen joint axis. The last column shows the largest arc length of any affected collision vertex. The gripper rotates one jaw while its nominal tool frame stays attached to the gripper body.

| Joint | Tool XYZ at minimum | Tool XYZ at maximum | Tool arc | Longest vertex arc |
| --- | --- | --- | ---: | ---: |
| shoulder_pan | (-24.8, 214.1, 96.5) | (-30.8, -212.2, 96.5) | 837.02 | 1052.6 |
| shoulder_lift | (61.4, -11.5, 310.5) | (-15.9, 30.5, -53.6) | 711.52 | 1001.0 |
| elbow_flex | (155.7, -62.6, 440.2) | (-44.1, 45.8, 49.6) | 765.24 | 807.5 |
| wrist_flex | (133.9, -50.8, 411.1) | (191.6, -82.2, 89.0) | 594.80 | 605.7 |
| wrist_roll | (234.9, -107.4, 96.6) | (234.4, -107.5, 96.5) | 6.70 | 546.7 |
| gripper | (235.5, -106.0, 96.5) | (235.5, -106.0, 96.5) | 0.00 | 185.7 |

## Sampled tool envelope

A deterministic five-dimensional Halton sequence with bases 2, 3, 5, 7 and 11 covers 65,536 combinations of arm angles. The gripper does not change tool XYZ. The sampled bounding box runs from `(-348.8, -448.0, -239.2)` to `(486.3, 447.1, 535.1)` mm. The largest sampled distance from the base origin is 553.8 mm. These finite samples can miss extremes.

**15,984 of 65,536 sampled tool positions are below the nominal table.** This box includes invalid poses. Samples are independent, with no path between them. Neither this sampling nor the one-axis analysis checks self-collision, cable routing, obstacles, dynamic tracking, load or physical end stops. No row constitutes permission to move hardware.

Regenerate from the `twin/` directory with NumPy installed and the model prepared. Run `python3 scripts/sweep.py` to rebuild this report or `python3 scripts/sweep.py --check` to compare it with the saved version.

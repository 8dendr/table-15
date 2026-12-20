# Static D435 view estimate

[provisional.json](provisional.json) describes the fixed side view of the SO-101 after the tape placement. Use it for visual comparisons at this pose only. Moving the camera or arm base invalidates the estimate.

The estimated camera optical center is **[178, 507, 190] mm** in robot base coordinates. `camera_from_base_mm` maps a homogeneous column vector [x, y, z, 1] in base millimetres into the rectified depth frame. Positive camera x points right, y down and z forward. The matrices use nested rows. Perspective projection uses the stored intrinsics, e.g. u = fx × x / z + ppx.

## Evidence

The D435 supplied 22 native 640×480 depth frames and 22 left infrared frames. The streams were captured sequentially, roughly 2.8 seconds apart. RUA snapshots about a minute before and three minutes after capture show identical joint readings, opening and last command ID. The streams were not synchronized to the encoders. This fit assumes the arm remained stationary. The infrared overlay followed the arm silhouette from the base through both fingers. Some edges differ around the camera mount, base and cables.

| Diagnostic | Points | Median | RMS | 90th percentile | Maximum |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fit region to nearest CAD sample | 14,501 | 1.765 mm | 4.132 mm | 5.761 mm | 64.950 mm |
| Withheld central strip to nearest CAD sample | 1,620 | 3.418 mm | 5.695 mm | 10.025 mm | 18.490 mm |
| Projected front surface vs measured axial depth | 13,930 | 4.087 mm | 10.124 mm | 15.376 mm | 82.230 mm |

The projected and measured depth silhouettes have **0.8481 intersection over union** inside the comparison crop. The nearest-surface measure can match a hidden surface. The projected depth comparison instead takes the closest rendered point at each shared pixel. Edges, wiring, unrelated objects and occlusion affect these errors. All selected points are included in the reported residuals, even when the fit downweights or excludes an outlier.

The withheld strip checks one part of the **same view**. These figures describe surface agreement. They cannot establish tool-tip accuracy, individual servo limits, or workspace clearance. The separate surveyed registration workflow uses independent landmarks and stricter checks. This result does not meet or substitute for that validation.

## Reproduction with the original private capture

The project intentionally omits the camera recordings and the diagnostic overlay. The script is specific to this image crop, pose and optical profile. It runs offline with Python 3.10+, NumPy, SciPy, trimesh and OpenCV. Given the original local recording and the unpacked SO-101 model, run the script from this directory.

```sh
python estimate.py /path/to/depth2.raw /path/to/robot-soft-gripper-camera.urdf
```

An optional `--overlay /local/private/check.png` saves a cropped infrared image with the projected contour. Keep this image private. The original file contains a one-line JSON header with intrinsics and millimetres per raw depth unit, followed by a JSON line [frame number, time in ms, byte count] and raw pixels per record. Depth is little-endian Z16 and IR is Y8.

The script takes per-pixel medians, rejects zero and saturated depth, and deprojects a fixed depth crop. It evaluates the URDF visual meshes at the recorded joint angles using the [receipt-derived jaw mapping](../../docs/control.md#reconstructing-the-jaw-angle). Seven approximate image locations initialize a perspective pose. Robust iterative closest point fitting refines it against 225,000 seeded surface samples. A central strip with camera x between −18 and +37 mm is excluded from ICP updates. The fixed seed, crop and pose must be replaced for a different scene.

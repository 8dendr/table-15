"""One frozen RealSense frame. No image leaves this process."""

from time import time_ns

import numpy as np


def depth_patch(z, x, y):
    patch = z[max(0, y - 2) : y + 3, max(0, x - 2) : x + 3]
    valid = patch[(0 < patch) & np.isfinite(patch)]
    if valid.size < 20 or not 0 < z[y, x] < 65535:
        raise ValueError("Missing depth. Select the center of a matte patch.")
    depth = float(np.median(valid))
    if np.ptp(np.percentile(valid, [10, 90])) > 8 or abs(z[y, x] - depth) > 5:
        raise ValueError("Mixed depth. Avoid edges and reflections.")
    return depth


def snapshot():
    import pyrealsense2 as rs

    pipe = rs.pipeline()
    cfg = rs.config()
    cfg.enable_stream(rs.stream.infrared, 1, 640, 480, rs.format.y8, 30)
    cfg.enable_stream(rs.stream.depth, 640, 480, rs.format.z16, 30)
    profile = pipe.start(cfg)
    try:
        dev = profile.get_device()
        if "D435" not in dev.get_info(rs.camera_info.name):
            raise ValueError("Select a D435")
        ds = profile.get_stream(rs.stream.depth).as_video_stream_profile()
        ir = profile.get_stream(rs.stream.infrared, 1).as_video_stream_profile()
        ex = ds.get_extrinsics_to(ir)
        if not (
            np.allclose(ex.rotation, np.eye(3).ravel(), atol=1e-5)
            and np.allclose(ex.translation, 0, atol=1e-5)
        ):
            raise ValueError("Depth and left IR viewpoints do not match")
        keys = ["width", "height", "ppx", "ppy", "fx", "fy"]
        dk, ik = ds.get_intrinsics(), ir.get_intrinsics()
        params = {k: getattr(dk, k) for k in keys}
        if not (
            all(np.isclose(params[k], getattr(ik, k)) for k in keys)
            and np.allclose(dk.coeffs, 0)
            and np.allclose(ik.coeffs, 0)
        ):
            raise ValueError("Requires matching rectified depth and left IR profiles")
        for _ in range(18):
            fs = pipe.wait_for_frames(4000)
        stamp = time_ns()
        d, i = fs.get_depth_frame(), fs.get_infrared_frame(1)
        if not d or not i or abs(d.get_timestamp() - i.get_timestamp()) > 10:
            raise ValueError("Incomplete or asynchronous frameset")
        z = np.asanyarray(d.get_data()).astype(float) * d.get_units() * 1000
        return np.asanyarray(i.get_data()).copy(), z, params, stamp
    finally:
        pipe.stop()


def capture(data):
    import cv2

    sample = "arm" in data
    rows = [{"id": "marker"}] if sample else data["points"]
    if not rows:
        raise ValueError("Expected survey targets or an arm snapshot")
    for row in rows:
        if not row.get("id") or (
            not sample and ("base_mm" not in row or row.get("split") not in {"fit", "holdout"})
        ):
            raise ValueError("Missing target ID, coordinates or split")
    image, z, params, stamp = snapshot()
    result = {"source": "D435", "intrinsics": params, "captured_unix_nano": str(stamp)}
    if sample:
        a = data["arm"]
        if abs(int(a["sampled_unix_nano"]) - stamp) > 20_000_000_000:
            raise ValueError("Use a fresh stationary arm snapshot within 20 seconds")
        result["arm"] = {
            k: a[k]
            for k in (
                "measured_joints_degrees",
                "gripper_opening",
                "tool",
                "mode",
                "interlocks",
                "sampled_unix_nano",
            )
        }
        result["offset_mm"] = data["offset_mm"]
    title = "D435 | Left IR"
    points = []
    msg = "Click center   Backspace undo   Esc cancel"

    def click(event, x, y, flags, param):
        nonlocal msg
        if (
            event != cv2.EVENT_LBUTTONDOWN
            or len(points) == len(rows)
            or not (0 <= x < 640 and 0 <= y < 480)
        ):
            return
        try:
            depth = depth_patch(z, x, y)
            row = rows[len(points)]
            fields = {"id": row["id"]}
            if not sample:
                fields.update(base_mm=row["base_mm"], split=row["split"])
            points.append(dict(fields, pixel=[x, y], depth_mm=depth))
            msg = f"{depth:.1f} mm   Backspace undo   Esc cancel"
        except ValueError as e:
            msg = str(e)

    cv2.namedWindow(title, cv2.WINDOW_AUTOSIZE)
    try:
        cv2.setMouseCallback(title, click)
        while True:
            view = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
            for p in points:
                cv2.drawMarker(view, tuple(p["pixel"]), (0, 255, 255), cv2.MARKER_CROSS, 10)
            panel = cv2.copyMakeBorder(view, 0, 60, 0, 0, cv2.BORDER_CONSTANT)
            remaining = len(points) < len(rows)
            label = f"Select {rows[len(points)]['id']}" if remaining else "Enter to save"
            for y, text in [(505, label), (528, msg)]:
                cv2.putText(
                    panel,
                    text,
                    (12, y),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.52,
                    (245, 245, 245),
                    1,
                    cv2.LINE_AA,
                )
            cv2.imshow(title, panel)
            key = cv2.waitKey(50) & 255
            if key == 27 or cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
                raise ValueError("Cancelled")
            if key in (8, 127) and points:
                points.pop()
            if key in (10, 13) and len(points) == len(rows):
                return dict(result, points=points)
    finally:
        cv2.destroyAllWindows()

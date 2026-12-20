"""Register native D435 depth to SO-101 base_link. No actuator or network access."""

import argparse
import json
from pathlib import Path

import numpy as np


LIMITS = {"rms_mm": 5.0, "max_mm": 10.0, "rms_px": 3.0, "max_px": 6.0}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def numbers(data, shape):
    a = np.asarray(data)
    require(
        a.dtype.kind in "iuf" and a.shape == shape and np.isfinite(a).all(),
        f"expected finite numbers of shape {shape}",
    )
    return a.astype(float)


def optics(data):
    require(data["source"] in ("D435", "synthetic"), "unsupported source")
    k = data["intrinsics"]
    size = numbers([k["width"], k["height"]], (2,))
    f = numbers([k["fx"], k["fy"]], (2,))
    center = numbers([k["ppx"], k["ppy"]], (2,))
    require(
        (size == [640, 480]).all() and (f > 0).all() and ((0 <= center) & (center < size)).all(),
        "invalid native 640x480 profile",
    )
    return f, center, size


def measurements(points, intrinsics):
    f, c, size = intrinsics
    uv = numbers([p["pixel"] for p in points], (len(points), 2))
    z = numbers([p["depth_mm"] for p in points], (len(points),))
    require(
        ((uv >= 0) & (uv < size)).all() and ((z > 0) & (z < 65535)).all(),
        "missing depth or pixel outside the depth frame",
    )
    # Z is axial depth. Rectified left infrared and depth have the same rays.
    return uv, np.column_stack((((uv - c) / f) * z[:, None], z))


def summary(predicted, observed, uv, intrinsics):
    f, c, size = intrinsics
    require((predicted[:, 2] > 0).all(), "point behind camera")
    projected = predicted[:, :2] / predicted[:, 2:] * f + c
    require(((projected >= 0) & (projected < size)).all(), "prediction outside camera")
    metrics = {"count": len(uv)}
    for unit, difference in [("mm", predicted - observed), ("px", projected - uv)]:
        residual = np.linalg.norm(difference, axis=1)
        metrics["rms_" + unit] = float(np.sqrt(np.mean(residual**2)))
        metrics["max_" + unit] = float(residual.max())
    return metrics


def acceptable(metrics):
    return all(0 <= metrics[key] <= value for key, value in LIMITS.items())


def fit(data):
    """Rigid least-squares fit with independent check landmarks and no outlier removal."""
    intrinsics = optics(data)
    pts = data["points"]
    n = len(pts)
    require(len({p["id"] for p in pts}) == n, "landmark IDs must be unique")
    require(all(p["split"] in ("fit", "holdout") for p in pts), "unknown split")
    train = np.array([p["split"] == "fit" for p in pts], bool)
    require(train.sum() >= 6 and (~train).sum() >= 3, "need 6 fit and 3 holdout landmarks")
    xyz = numbers([p["base_mm"] for p in pts], (n, 3))
    uv, cam = measurements(pts, intrinsics)
    for coords, threshold in [(xyz, 10), (uv, 5)]:
        for i, point in enumerate(coords[:-1]):
            require(
                (np.linalg.norm(coords[i + 1 :] - point, axis=1) >= threshold).all(),
                "coincident or closely spaced landmark locations",
            )
    for group, axis, minimum in [(xyz[train], 2, 10), (xyz[~train], 1, 10)]:
        spread = np.linalg.svd(group - group.mean(axis=0), compute_uv=False)
        require(
            spread[axis] / np.sqrt(len(group)) >= minimum,
            "spread landmarks farther apart in 3D, using multiple heights",
        )
    a, b = xyz[train], cam[train]
    ac, bc = a.mean(axis=0), b.mean(axis=0)
    u, _, vt = np.linalg.svd((a - ac).T @ (b - bc))
    # Force a proper rotation even when an input axis has been mirrored.
    if np.linalg.det(vt.T @ u.T) < 0:
        vt[-1] *= -1
    rot = vt.T @ u.T
    transform = np.eye(4)
    transform[:3, :3] = rot
    transform[:3, 3] = bc - rot @ ac
    predicted = xyz @ rot.T + transform[:3, 3]
    result = {
        "source": data["source"],
        "intrinsics": data["intrinsics"],
        "camera_from_base_mm": transform.tolist(),
        "base_from_camera_mm": np.linalg.inv(transform).tolist(),
    }
    for label, mask in [("fit", train), ("holdout", ~train)]:
        m = summary(predicted[mask], cam[mask], uv[mask], intrinsics)
        err = np.linalg.norm(predicted[mask] - cam[mask], axis=1)
        worst = pts[np.flatnonzero(mask)[np.argmax(err)]]["id"]
        require(acceptable(m), f"{label} failed, largest 3D error at {worst!r} — {m}")
        result[label] = m
    return result


def marker(arm, offset):
    """Rotate a fixed marker offset by the measured XYZW tool quaternion."""
    p = numbers(arm["tool"]["position_mm"], (3,))
    q = numbers(arm["tool"]["quaternion"], (4,))
    require(abs(np.linalg.norm(q) - 1) < 0.002, "invalid tool quaternion")
    x, y, z, w = q / np.linalg.norm(q)
    v = np.array([x, y, z])
    return p + 2 * np.cross(v, np.cross(v, offset) + w * offset) + offset


def verify(reg, samples):
    intrinsics = optics(reg)
    require(
        reg["fit"]["count"] >= 6
        and reg["holdout"]["count"] >= 3
        and all(acceptable(reg[part]) for part in ("fit", "holdout")),
        "registration has not passed residual checks",
    )
    mat = numbers(reg["camera_from_base_mm"], (4, 4))
    inverse = numbers(reg["base_from_camera_mm"], (4, 4))
    r = mat[:3, :3]
    require(
        np.allclose(mat @ inverse, np.eye(4))
        and np.allclose(r.T @ r, np.eye(3))
        and np.isclose(np.linalg.det(r), 1)
        and np.allclose(mat[3], [0, 0, 0, 1]),
        "invalid registration transform",
    )
    require(len(samples) > 0, "no observations")
    offset = numbers(samples[0]["offset_mm"], (3,))
    poses, joints, openings, points = [], [], [], []
    seen = set()
    for data in samples:
        require(
            data["source"] == reg["source"] and data["intrinsics"] == reg["intrinsics"],
            "different observation source or camera profile",
        )
        require(np.array_equal(numbers(data["offset_mm"], (3,)), offset), "marker offset changed")
        a = data["arm"]
        require(
            a["mode"] == "holding" and a["interlocks"] == [],
            "require a holding pose without interlocks",
        )
        stamp = int(a["sampled_unix_nano"])
        require(stamp > 0 and stamp not in seen, "missing or duplicate arm sample")
        if data["source"] == "D435":
            require(
                abs(int(data["captured_unix_nano"]) - stamp) <= 20_000_000_000,
                "arm and camera timestamps differ by more than 20 seconds",
            )
        seen.add(stamp)
        require(len(data["points"]) == 1, "expected one marker per static sample")
        points.append(data["points"][0])
        poses.append(marker(a, offset))
        joints.append(numbers(a["measured_joints_degrees"], (5,)))
        g = float(numbers(a["gripper_opening"], ()))
        require(0 <= g <= 1, "invalid gripper fraction")
        openings.append(g)
    uv, cam = measurements(points, intrinsics)
    predicted = np.array(poses) @ r.T + mat[:3, 3]
    stats = summary(predicted, cam, uv, intrinsics)
    errors = np.linalg.norm(predicted - cam, axis=1)
    require(
        acceptable(stats), f"marker verification failed at sample {np.argmax(errors) + 1} — {stats}"
    )
    return {
        "source": reg["source"],
        "marker": stats,
        "errors_mm": errors.tolist(),
        "sample_min_deg": np.min(joints, axis=0).tolist(),
        "sample_max_deg": np.max(joints, axis=0).tolist(),
        "sample_opening_range": [min(openings), max(openings)],
    }


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for cmd in ("capture", "fit"):
        p = commands.add_parser(cmd)
        p.add_argument("input", type=Path)
        p.add_argument("output", type=Path)
    p = commands.add_parser("verify")
    p.add_argument("registration", type=Path)
    p.add_argument("samples", type=Path, nargs="+")
    args = parser.parse_args()
    try:
        if args.command == "verify":
            print(
                json.dumps(
                    verify(read(args.registration), [read(path) for path in args.samples]),
                    indent=2,
                    allow_nan=False,
                )
            )
            return
        require(not args.output.exists(), "choose a new output file for this run")
        data = read(args.input)
        if args.command == "capture":
            from d435 import capture

            result = capture(data)
        else:
            result = fit(data)
            print(json.dumps({k: result[k] for k in ("source", "fit", "holdout")}, indent=2))
        text = json.dumps(result, indent=2, allow_nan=False)
        with args.output.open("x", encoding="utf-8") as out:
            out.write(text + "\n")
        print(f"Wrote {args.output}")
    except (
        OSError,
        ImportError,
        ValueError,
        RuntimeError,
        TypeError,
        KeyError,
        OverflowError,
        np.linalg.LinAlgError,
    ) as e:
        parser.exit(1, f"No result — {e}\n")


if __name__ == "__main__":
    main()

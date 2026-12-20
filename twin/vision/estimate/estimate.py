"""Offline, diagnostic projection of a stationary SO-101 onto a D435 frame."""

import argparse
import json
import warnings
from scipy.optimize import least_squares
from scipy.spatial import cKDTree
from pathlib import Path
import xml.etree.ElementTree as ET
import cv2
import numpy as np
from scipy.spatial.transform import Rotation
import trimesh


def origin(element):
    o = element.find("origin")
    result = np.eye(4)
    if o is not None:
        result[:3, :3] = Rotation.from_euler(
            "xyz", np.fromstring(o.get("rpy", "0 0 0"), sep=" ")
        ).as_matrix()
        result[:3, 3] = np.fromstring(o.get("xyz", "0 0 0"), sep=" ") * 1000
    return result


def geometry(model, joints, jaw_radians):
    root = ET.parse(model)
    angles = dict(
        zip(
            ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll"),
            joints,
            strict=True,
        )
    )
    angles["gripper"] = jaw_radians
    transforms = {}
    surfaces = []

    def visit(link, T):
        transforms[link] = T
        for visual in root.findall(f"./link[@name='{link}']/visual"):
            mesh = visual.find("geometry/mesh")
            if mesh is not None:
                m = trimesh.load_mesh(model.parent / mesh.get("filename"), process=False)
            else:
                m = trimesh.creation.box(
                    extents=np.fromstring(visual.find("geometry/box").get("size"), sep=" ")
                )
            m.apply_scale(1000)
            m.apply_transform(T @ origin(visual))
            surfaces.append(m)
        for joint in root.findall("./joint"):
            if joint.find("parent").get("link") != link:
                continue
            A = origin(joint)
            if joint.get("type") == "revolute":
                axis = np.fromstring(joint.find("axis").get("xyz"), sep=" ")
                A[:3, :3] = (
                    A[:3, :3] @ Rotation.from_rotvec(axis * angles[joint.get("name")]).as_matrix()
                )
            visit(joint.find("child").get("link"), T @ A)

    visit("base_link", np.eye(4))
    return trimesh.util.concatenate(surfaces), transforms


def projection(points, T, K):
    p = points @ T[:3, :3].T + T[:3, 3]
    uvz = p @ K.T
    return uvz[:, :2] / uvz[:, 2:], p[:, 2]


# These measurements and crop coordinates only apply to this one side view.
JOINTS = [
    0.49791171763860465,
    -0.1530531717500233,
    0.008771634780874824,
    1.4185708856973671,
    -1.397133959635665,
]
OPENING = 0.11714285714285712
SEED_UV = [[440, 289], [420, 246], [405, 211], [406, 119], [318, 125], [298, 153], [292, 226]]
LINKS = [
    "base_link",
    "shoulder_link",
    "upper_arm_link",
    "lower_arm_link",
    "wrist_link",
    "gripper_link",
    "gripper_frame_link",
]


def load_capture(path):
    depth, ir = [], []
    with path.open("rb") as f:
        meta = json.loads(f.readline())
        if (meta["width"], meta["height"]) != (640, 480) or any(meta["coeffs"]):
            raise ValueError("Expected this capture's rectified 640x480 D435 stream")
        while line := f.readline():
            _, _, size = json.loads(line)
            if size not in (307200, 614400):
                raise ValueError("Unknown capture record")
            dt = "<u2" if size == 614400 else "u1"
            array = np.frombuffer(f.read(size), dt).reshape(480, 640)
            (depth if size == 614400 else ir).append(array)
    if len(depth) != 22 or len(ir) != 22:
        raise ValueError("Expected 22 depth and 22 left IR images")
    z = np.array(depth, dtype=float)
    z[(z <= 0) | (z == 65535)] = np.nan
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="All-NaN slice encountered")
        z = np.nanmedian(z, axis=0) * meta["scale"]
    return meta, z, np.median(ir, axis=0).astype(np.uint8)


def correspondences(z, K):
    v, u = np.indices(z.shape)
    xyz = np.dstack(((u - K[0, 2]) / K[0, 0] * z, (v - K[1, 2]) / K[1, 1] * z, z))
    selected = ((u > 245) & (u < 425) & (v > 100) & (v < 233) & (z > 450) & (z < 620)) | (
        (u > 386) & (u < 490) & (v > 225) & (v < 280) & (z > 465) & (z < 545)
    )
    observed = xyz[selected]
    # Withhold a central section of the horizontal forearm from the ICP updates.
    held = (observed[:, 0] > -18) & (observed[:, 0] < 37)
    if held.sum() < 500 or (~held).sum() < 5000:
        raise ValueError("Insufficient coverage within this view's fixed crop")
    return observed, selected, held


def align(points, normals, observed, T, tree):
    """Robust point-to-plane ICP with a small point-to-point term."""
    for cutoff in np.r_[np.linspace(45, 8, 35), np.linspace(8, 7, 10)]:
        d, idx = tree.query((observed - T[:3, 3]) @ T[:3, :3])
        keep = d < cutoff
        if keep.sum() < 1000:
            raise ValueError("ICP lost the arm")
        target = observed[keep]
        m, n = points[idx[keep]], normals[idx[keep]]

        def residual(v):
            r = Rotation.from_rotvec(v[:3]).as_matrix()
            x = ((target - (T[:3, 3] + v[3:])) @ T[:3, :3]) @ r
            delta = x - m
            return np.column_stack((delta * 0.35, (delta * n).sum(1))).ravel()

        step = least_squares(
            residual, np.zeros(6), loss="soft_l1", f_scale=cutoff * 0.3, max_nfev=8
        ).x
        T[:3, :3] = T[:3, :3] @ Rotation.from_rotvec(step[:3]).as_matrix()
        T[:3, 3] += step[3:]
    return T


def errors(d):
    return {
        "count": len(d),
        "median_mm": round(float(np.median(d)), 3),
        "rms_mm": round(float(np.sqrt(np.mean(d * d))), 3),
        "p90_mm": round(float(np.percentile(d, 90)), 3),
        "max_mm": round(float(np.max(d)), 3),
    }


def evaluate_projection(points, T, K, z, selected, ir, overlay):
    uv, d = projection(points, T, K)
    x, y = np.round(uv).astype(int).T
    if not ((x >= 0) & (y >= 0) & (x < 640) & (y < 480) & (d > 0)).all():
        raise ValueError("Model extends outside this view")
    buffer = np.full(z.shape, np.inf)
    np.minimum.at(buffer, (y, x), d)
    footprint = cv2.morphologyEx(
        np.isfinite(buffer).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)
    )
    if overlay:
        out = cv2.cvtColor(ir, cv2.COLOR_GRAY2BGR)
        contours = cv2.findContours(footprint, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]
        cv2.drawContours(out, contours, -1, (0, 180, 250), 1)
        if not cv2.imwrite(str(overlay), out[80:320, 225:515]):
            raise ValueError("Could not save local overlay")
    # Exclude the desk beneath the robot from this comparison.
    v, u = np.indices(z.shape)
    region = (u > 240) & (u < 505) & (v > 99) & (v < 280)
    model = footprint.astype(bool) & region
    actual = selected & region
    shared = model & actual & np.isfinite(buffer)
    return {
        "silhouette_iou": round(float((actual & model).sum() / (actual | model).sum()), 4),
        "visible_depth_difference": errors(np.abs(buffer[shared] - z[shared])),
    }


def run(capture, model, overlay):
    meta, z, ir = load_capture(capture)
    K = np.array([[meta["fx"], 0, meta["ppx"]], [0, meta["fy"], meta["ppy"]], [0, 0, 1.0]])
    profile = Path(__file__).resolve().parents[2] / "fixtures" / "table15.json"
    lo, hi = json.loads(profile.read_text())["limits_rad"][-1]
    mesh, frames = geometry(model, JOINTS, lo + OPENING * (hi - lo))
    points, idx = trimesh.sample.sample_surface(mesh, 225_000, seed=10)
    reference = np.array([frames[name][:3, 3] for name in LINKS])
    ok, r, t = cv2.solvePnP(reference, np.array(SEED_UV, float), K, None)
    if not ok:
        raise ValueError("Failed to initialize camera pose")
    init = np.eye(4)
    init[:3, :3] = cv2.Rodrigues(r)[0]
    init[:3, 3] = t.ravel()
    obs, selected, held = correspondences(z, K)
    tree = cKDTree(points)
    T = align(points, mesh.face_normals[idx], obs[~held], init, tree)
    d = tree.query((obs - T[:3, 3]) @ T[:3, :3])[0]
    return {
        "source": "D435",
        "status": "provisional_single_pose",
        "method": "sequential captures, visually seeded PnP and robust surface ICP",
        "limitations": "Assumes a stationary arm and fixed camera. Same-view error on a subset of depth pixels. No independent registration or physical range validation.",
        "depth_frames": 22,
        "ir_frames": 22,
        "intrinsics": {k: meta[k] for k in ("width", "height", "fx", "fy", "ppx", "ppy")},
        "measured_joints_rad": JOINTS,
        "gripper_opening": OPENING,
        "camera_from_base_mm": T.round(8).tolist(),
        "base_from_camera_mm": np.linalg.inv(T).round(8).tolist(),
        "fit_nearest_surface": errors(d[~held]),
        "holdout_nearest_surface": errors(d[held]),
        "projection": evaluate_projection(points, T, K, z, selected, ir, overlay),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("capture", type=Path)
    cli.add_argument("urdf", type=Path)
    cli.add_argument("--overlay", type=Path, help="Optional private diagnostic image")
    args = cli.parse_args()
    print(json.dumps(run(args.capture, args.urdf, args.overlay), indent=2, allow_nan=False))

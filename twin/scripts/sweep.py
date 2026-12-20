"""Offline single-joint arc analysis of the pinned Table 15 model. Requires NumPy."""
import argparse
from itertools import product
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from model import CHECKSUMS, URDF, verified

ROOT = Path(__file__).resolve().parents[1]
TOOL = "gripper_frame_link"
N = 65536


def origin(element):
    obj = element.find("origin")
    result = np.eye(4)
    if obj is None:
        return result
    result[:3, 3] = np.fromstring(obj.get("xyz", "0 0 0"), sep=" ") * 1000
    for i, angle in enumerate(np.fromstring(obj.get("rpy", "0 0 0"), sep=" ")):
        a, b = (i + 1) % 3, (i + 2) % 3
        c, s = math.cos(angle), math.sin(angle)
        rows = result[[a, b], :3]
        result[[a, b], :3] = np.array([[c, -s], [s, c]]) @ rows
    return result


def vertices(folder, shape):
    """Vertices of all triangles or corners of a box in the parent link frame."""
    mesh = shape.find("geometry/mesh")
    if mesh is None:
        size = np.fromstring(shape.find("geometry/box").get("size"), sep=" ")
        xyz = np.array(list(product((-0.5, 0.5), repeat=3))) * size
    else:
        if mesh.get("scale") or mesh.get("filename") not in CHECKSUMS:
            raise ValueError("Unsupported or unknown mesh")
        dtype = [("n", "<f4", 3), ("xyz", "<f4", (3, 3)), ("flags", "<u2")]
        records = np.fromfile(folder / mesh.get("filename"), dtype=dtype, offset=84)
        xyz = np.unique(records["xyz"].reshape(-1, 3), axis=0)
    transform = origin(shape)
    return (xyz * 1000.0) @ transform[:3, :3].T + transform[:3, 3]


def geometry(root, names):
    folder = root / "model"
    for name in CHECKSUMS:
        if not verified((folder / name).read_bytes(), name):
            raise ValueError(f"Invalid model file {name}")
    robot = ET.parse(folder / URDF)
    joints = []
    descendants = {"base_link": set()}
    pending = robot.findall("joint")
    while pending:
        item = next(j for j in pending if j.find("parent").get("link") in descendants)
        pending.remove(item)
        child = item.find("child").get("link")
        parent = item.find("parent").get("link")
        idx = None
        if item.get("type") != "fixed":
            if item.get("type") != "revolute" or item.find("axis").get("xyz") != "0 0 1":
                raise ValueError("Expected an SO-101 local Z revolute joint")
            idx = names.index(item.get("name"))
        joints.append((parent, child, origin(item), idx))
        descendants[child] = descendants[parent] | ({idx} if idx is not None else set())
    points = {}
    for link in robot.findall("link"):
        name = link.get("name")
        if name != "base_link" and link.findall("collision"):
            points[name] = np.vstack([vertices(folder, v) for v in link.findall("collision")])
    return joints, descendants, points


def poses(joints, q):
    """Batched URDF transforms, all translations in mm."""
    transforms = {"base_link": np.broadcast_to(np.eye(4), (len(q), 4, 4))}
    for parent, child, offset, i in joints:
        t = transforms[parent] @ offset
        if i is not None:
            c, s = np.cos(q[:, i]), np.sin(q[:, i])
            x, y = t[:, :3, 0].copy(), t[:, :3, 1].copy()
            t[:, :3, 0] = x * c[:, None] + y * s[:, None]
            t[:, :3, 1] = y * c[:, None] - x * s[:, None]
        transforms[child] = t
    return transforms


def clearance(points, pivot, axis, lo, hi):
    """Exact Z extrema and union of intervals below zero over one revolution or less."""
    # Rodrigues' formula gives z = a + b cos(delta) + c sin(delta).
    v = points - pivot
    a = pivot[2] + axis[2] * (v @ axis)
    b = points[:, 2] - a
    c = axis[0] * v[:, 1] - axis[1] * v[:, 0]
    radius = np.hypot(b, c)
    # Each vertex is below the table around the minimum of its sinusoid.
    phase = np.arctan2(c, b) + np.pi
    widths = np.arccos(np.clip(a / np.maximum(radius, 1e-15), -1, 1))
    floor = min((a + b * math.cos(t) + c * math.sin(t)).min() for t in (lo, hi))
    spans = []
    for turn in (-2, -1, 0, 1):
        center = phase + turn * math.tau
        interior = (lo <= center) & (center <= hi)
        if interior.any():
            floor = min(floor, (a - radius)[interior].min())
        start = np.maximum(lo, center - widths)
        end = np.minimum(hi, center + widths)
        valid = (start < end) & (a < radius)
        if valid.any():
            spans.append(np.column_stack((start[valid], end[valid])))
    merged = []
    if spans:
        pairs = np.vstack(spans)
        pairs = pairs[np.argsort(pairs[:, 0])]
        stop = np.maximum.accumulate(pairs[:, 1])
        breaks = np.where(pairs[1:, 0] > stop[:-1] + 1e-12)[0] + 1
        merged = list(zip(pairs[np.r_[0, breaks], 0], stop[np.r_[breaks - 1, -1]]))
    return floor, merged


def workspace(joints, limits):
    """Halton sequence, dimensions 1–5. The gripper branch leaves the tool fixed."""
    u = np.zeros((N, 6))
    for column, base in enumerate((2, 3, 5, 7, 11)):
        samples = np.arange(1, N + 1)
        weight = 1.0
        while samples.any():
            weight /= base
            samples, digits = np.divmod(samples, base)
            u[:, column] += weight * digits
    q = limits[:, 0] + u * (limits[:, 1] - limits[:, 0])
    return np.vstack([poses(joints, chunk)[TOOL][:, :3, 3] for chunk in np.split(q, 16)])


def vector(v):
    return "(" + ", ".join(f"{x:.1f}" for x in v) + ")"


def report(root):
    config = json.loads((root / "fixtures/table15.json").read_text())
    ref = json.loads((root / "fixtures/pick-place.json").read_text())[-1]
    names = config["names"]
    limits = np.array(config["limits_rad"])
    lo, hi = limits.T
    q = np.r_[np.radians(ref["degrees"]), lo[-1] + ref["opening"] * (hi[-1] - lo[-1])]
    if not ((lo <= q) & (q <= hi) & (hi - lo <= math.tau)).all():
        raise ValueError("Reference angles outside the expected single-turn intervals")
    joints, ancestors, points = geometry(root, names)
    home = {k: t[0] for k, t in poses(joints, q[None]).items()}
    tool = home[TOOL][:3, 3]
    if np.linalg.norm(tool - ref["mm"]) > 0.5:
        raise ValueError("Reference does not match the selected model")
    xyz = {k: p @ home[k][:3, :3].T + home[k][:3, 3] for k, p in points.items()}
    floor = min(v[:, 2].min() for v in xyz.values())
    if floor < 0:
        raise ValueError("A fixed part of at least one sweep starts below the table")
    paths, table = [], []
    for i, name in enumerate(names):
        link = next(child for _, child, _, index in joints if index == i)
        axis, pivot = home[link][:3, 2], home[link][:3, 3]
        affected = np.vstack([v for k, v in xyz.items() if i in ancestors[k]])
        low, high = limits[i]
        start, end = low - q[i], high - q[i]
        minimum, intervals = clearance(affected, pivot, axis, start, end)
        minimum = min([minimum] + [v[:, 2].min() for k, v in xyz.items() if i not in ancestors[k]])
        pair = np.repeat(q[None], 2, axis=0)
        pair[:, i] = limits[i]
        endpoints = poses(joints, pair)[TOOL][:, :3, 3]
        angle = high - low
        arc = np.linalg.norm(np.cross(axis, tool - pivot)) * angle if i in ancestors[TOOL] else 0
        longest = np.linalg.norm(np.cross(axis, affected - pivot), axis=1).max() * angle
        ranges = ", ".join(f"{math.degrees(a + q[i]):.2f}° to {math.degrees(b + q[i]):.2f}°"
                           for a, b in intervals) or "None"
        paths.append(f"| {name} | {vector(endpoints[0])} | {vector(endpoints[1])} | {arc:.2f} | {longest:.1f} |")
        table.append(f"| {name} | {math.degrees(low):.2f}° | {math.degrees(high):.2f}° | "
                     f"{math.degrees(angle):.2f}° | {minimum:.1f} | {ranges} |")
    samples = workspace(joints, limits)
    below = int((samples[:, 2] < 0).sum())
    return f"""# Table 15 joint sweeps

**Offline geometry only.** Each row varies exactly one joint between the limits in [table15.json](../fixtures/table15.json). All other axes stay at the final **{ref['label']}** sample in [pick-place.json](../fixtures/pick-place.json). A sweep here is a mathematical interval. The endpoints and intervening poses may be physically impossible.

The starting joint vector in degrees is `{vector(np.degrees(q))}`. It gives tool XYZ `{vector(tool)}` mm in the base frame. The gripper angle is estimated from opening {ref['opening']:.4f}. The first five limits come from RUA compile metadata. The gripper bounds are inferred from four historical command targets. None were independently measured by the RealSense.

## Table crossings

The plane is Z = 0 mm at the base. The lowest non-base vertex at the reference pose is {floor:.1f} mm above that plane. A negative minimum indicates penetration in the model. Ranges show where any non-base geometry falls below the plane, rounded to two decimals.

| Joint | Minimum | Maximum | Span | Lowest Z (mm) | Below plane |
| --- | ---: | ---: | ---: | ---: | --- |
{chr(10).join(table)}

The calculation uses all non-base collision STL vertices plus the corners of the nominal wrist camera box. For each vertex downstream of the rotating joint, height has the form `a + b cos(δ) + c sin(δ)`, where δ is the angle relative to the reference. The analysis checks endpoints, interior minima and the union of below-plane intervals analytically. No controller leeway is applied.

## Paths in millimetres

The tool follows a circular arc about the chosen joint axis. The last column shows the largest arc length of any affected collision vertex. The gripper rotates one jaw while its nominal tool frame stays attached to the gripper body.

| Joint | Tool XYZ at minimum | Tool XYZ at maximum | Tool arc | Longest vertex arc |
| --- | --- | --- | ---: | ---: |
{chr(10).join(paths)}

## Sampled tool envelope

A deterministic five-dimensional Halton sequence with bases 2, 3, 5, 7 and 11 covers {N:,} combinations of arm angles. The gripper does not change tool XYZ. The sampled bounding box runs from `{vector(samples.min(0))}` to `{vector(samples.max(0))}` mm. The largest sampled distance from the base origin is {np.linalg.norm(samples, axis=1).max():.1f} mm. These finite samples can miss extremes.

**{below:,} of {N:,} sampled tool positions are below the nominal table.** This box includes invalid poses. Samples are independent, with no path between them. Neither this sampling nor the one-axis analysis checks self-collision, cable routing, obstacles, dynamic tracking, load or physical end stops. No row constitutes permission to move hardware.

Regenerate from the `twin/` directory with NumPy installed and the model prepared. Run `python3 scripts/sweep.py` to rebuild this report or `python3 scripts/sweep.py --check` to compare it with the saved version.
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--stdout", action="store_true")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    text = report(args.root)
    path = args.root / "docs/sweep.md"
    if args.stdout:
        print(text, end="")
    elif args.check:
        if text != path.read_text():
            parser.exit(1, "Saved report differs from this calculation.\n")
        print("Sweep report verified")
    else:
        path.write_text(text)
        print(path)

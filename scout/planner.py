"""Geometry is in millimetres and degrees. Poses describe pen centres and long axes."""

import math


class Pause(Exception):
    """Operator attention required. No speculative next move."""


def near(a, b, cfg):
    angle = abs((a[2] - b[2] + 90) % 180 - 90)
    return math.dist(a[:2], b[:2]) <= cfg["tolerance_mm"] and angle <= cfg["tolerance_deg"]


def axes(pose):
    a = math.radians(pose[2])
    return (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def overlaps(a, b, cfg):
    # Separating axis test for two rectangles, padded for finger clearance.
    half = [v / 2 for v in cfg["clearance_size_mm"]]

    def radius(p, axis):
        return sum(r * abs(dot(u, axis)) for r, u in zip(half, axes(p)))

    delta = a[0] - b[0], a[1] - b[1]
    return all(abs(dot(delta, u)) <= radius(a, u) + radius(b, u) for u in axes(a) + axes(b))


def clear(pose, scene, cfg, exclude=None):
    if any(overlaps(pose, p, cfg) for c, p in scene["pens"].items() if c != exclude):
        return False
    for x, y, r in scene["unknown"]:
        delta = x - pose[0], y - pose[1]
        if all(
            abs(dot(delta, u)) <= length / 2 + r
            for u, length in zip(axes(pose), cfg["clearance_size_mm"])
        ):
            return False
    return True


def validate_layout(layout, cfg):
    if not layout or set(layout) != set(cfg["layout"]):
        raise Pause("Expected one slot for each configured pen.")
    all_poses = [*layout.values(), cfg["buffer"], cfg["output"]]
    for i, p in enumerate(all_poses):
        if len(p) != 3 or not all(map(math.isfinite, p)):
            raise Pause("Invalid pose.")
        if any(overlaps(p, q, cfg) for q in all_poses[:i]):
            raise Pause("Reference slots, output and buffer must be separated.")


def arrange(scene, layout, cfg):
    """Return just the next pick. Replan from a fresh scene after each transfer."""
    pens = scene["pens"]
    wrong = [c for c, p in layout.items() if not near(pens[c], p, cfg)]
    for c in wrong:
        if clear(layout[c], scene, cfg, c):
            return c, layout[c]
    if not wrong:
        if any(not clear(p, scene, cfg, c) for c, p in layout.items()):
            raise Pause("Unknown obstruction in the reference tray.")
        return None
    if clear(cfg["buffer"], scene, cfg):
        for c in wrong:
            if any(c != other and overlaps(pens[c], layout[other], cfg) for other in wrong):
                return c, cfg["buffer"]
    raise Pause("Destination obstructed or buffer unavailable. Clear it and rescan.")

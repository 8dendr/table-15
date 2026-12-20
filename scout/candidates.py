"""Scene-local labels and conservative comparison of observed mixed objects.

Matching works on plain JSON values, so offline demos need no computer vision packages.
"""

import math


def similar(a, b):
    """Compare dimensions, appearance and silhouette independent of position and heading."""
    try:
        da, db = a["descriptor"], b["descriptor"]
        if (
            len(da) != 12
            or len(db) != 12
            or not all(math.isfinite(x) and 0 <= x <= 1 for x in (*da, *db))
        ):
            return False
        for key, tolerance in [("length", 0.09), ("width", 0.11), ("area", 0.13)]:
            x, y = a[key], b[key]
            if not (
                math.isfinite(x)
                and math.isfinite(y)
                and min(x, y) > 0
                and abs(x - y) <= max(x, y) * tolerance
            ):
                return False
        return (
            math.dist(da[:3], db[:3]) <= 0.15
            and math.dist(da[3:9], db[3:9]) <= 0.28
            and math.dist(da[9:], db[9:]) <= 0.12
        )
    except (KeyError, TypeError, ValueError, OverflowError):
        return False


def matches(a, b):
    """Only uniquely identifiable, isolated candidates are eligible for reidentification."""
    return (
        isinstance(a, dict)
        and isinstance(b, dict)
        and a.get("valid") is True
        and b.get("valid") is True
        and similar(a, b)
    )


def describe(plane, blob, region, foreground, pose, length, width, area, obstacle, settings, scale):
    import cv2 as cv
    import numpy as np

    # Ignore fringes from JPEG edges while keeping a full physical footprint.
    interior = cv.erode(region, np.ones((3, 3), np.uint8))
    body = (interior > 0) & (foreground > 0)
    pixels = plane[body] if body.any() else plane[region > 0]
    color = np.percentile(pixels, [50, 10, 90], axis=0).flatten() / 255
    fill = min(1, area / max(length * width, 1e-6))
    solidity = min(1, area * scale**2 / max(1, cv.contourArea(cv.convexHull(blob))))
    compactness = min(1, 4 * math.pi * area * scale**2 / max(1, cv.arcLength(blob, True) ** 2))
    descriptor = [round(float(x), 4) for x in [*color, fill, solidity, compactness]]
    # Materially uneven colour, gaps, and concavities may be touching or stacked objects.
    uniform = np.mean(np.linalg.norm(pixels / 255 - color[:3], axis=1) < 0.19) >= 0.82
    valid = bool(
        area >= max(15, settings.get("min_area_mm2", 50))
        and width >= max(3, settings.get("min_width_mm", 5))
        and length <= settings.get("max_length_mm", 180)
        and fill >= 0.69
        and solidity >= 0.9
        and body.sum() >= 0.90 * np.count_nonzero(interior)
        and uniform
    )
    return {
        "pose": pose,
        "length": length,
        "width": width,
        "area": area,
        "valid": valid,
        "descriptor": descriptor,
        "obstacle": obstacle,
    }


def label(items, pen_rects, settings):
    """Assign temporary IDs. Mark uncertain and crowded items ineligible for handling."""
    import cv2 as cv

    gap = max(2, settings.get("gap_mm", 5))

    def rectangle(item):
        x, y, theta = item["pose"]
        return ((x, y), (item["length"] + gap, item["width"] + gap), theta)

    items.sort(key=lambda item: tuple(item["pose"][:2]))
    for n, item in enumerate(items):
        item["id"] = f"C{n + 1}"
        for other in [*items[:n], *pen_rects]:
            if cv.rotatedRectangleIntersection(rectangle(item), rectangle(other))[0] or (
                "descriptor" in other and similar(item, other)
            ):
                item["valid"] = False
                other["valid"] = False


def consistent(first, second):
    """Require a unique nearby observation in both frames, including rejected obstacles."""
    remaining = list(first)
    for item in second:
        nearby = [a for a in remaining if math.dist(item["pose"][:2], a["pose"][:2]) <= 2]
        if len(nearby) != 1:
            return False
        previous = nearby[0]
        if previous["valid"] != item["valid"] or not similar(previous, item):
            return False
        delta = abs((item["pose"][2] - previous["pose"][2] + 90) % 180 - 90)
        if item["length"] > 1.1 * item["width"] and delta > 5:
            return False
        remaining.remove(previous)
    return not remaining


def annotate(plane, items, pens, origin, scale):
    """Label the rectified crop only. No inspection area or full camera frame leaves here."""
    import cv2 as cv

    image = plane.copy()
    height, width = image.shape[:2]
    marks = [(key, pose) for key, pose in pens.items()]
    marks.extend((item["id"], item["pose"]) for item in items)
    placed = []
    for name, pose in marks:
        cx, cy = [round((pose[i] - origin[i]) * scale) for i in (0, 1)]
        (w, h), baseline = cv.getTextSize(name, cv.FONT_HERSHEY_SIMPLEX, 0.52, 1)
        w += 8
        h += baseline + 6
        # Prefer a short leader. Keep labels inside the image and off previous labels.
        for distance in (14, 36, 58):
            for dx, dy in (
                (-w // 2, -h - distance),
                (-w // 2, distance),
                (distance, -h // 2),
                (-distance - w, -h // 2),
            ):
                x = max(0, min(width - w - 1, cx + dx))
                y = max(0, min(height - h - 1, cy + dy))
                if not any(x < r and x + w > l and y < b and y + h > t for l, t, r, b in placed):
                    break
            else:
                continue
            break
        else:
            raise RuntimeError("Scene too crowded for unique visual labels. Space objects apart.")
        placed.append((x, y, x + w, y + h))
        for color, stroke in [((255, 255, 255), 3), ((0, 0, 0), 1)]:
            cv.line(image, (cx, cy), (x + w // 2, y + h // 2), color, stroke, cv.LINE_AA)
            cv.circle(image, (cx, cy), 3, color, stroke, cv.LINE_AA)
        cv.rectangle(image, (x, y), (x + w, y + h), (0, 0, 0), cv.FILLED)
        cv.putText(
            image,
            name,
            (x + 4, y + h - baseline - 3),
            cv.FONT_HERSHEY_SIMPLEX,
            0.52,
            (255, 255, 255),
            1,
            cv.LINE_AA,
        )
    return cv.imencode(".jpg", image, [cv.IMWRITE_JPEG_QUALITY, 95])[1].tobytes()

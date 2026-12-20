"""Read three long colored barrels in an unmirrored arm-camera frame."""
import cv2 as cv
import numpy as np

from ..planner import Pause


def require(condition, message):
    if not condition:
        raise Pause(message)


def read_order(image, *, top_down=False):
    """Fit axes at the center of a wrist image, in its original coordinates."""
    require(image is not None and image.shape == (240, 320, 3), "Need the wrist view")
    if top_down:
        image = cv.transpose(image)
    midline = image.shape[0] / 2
    h, s, v = cv.split(cv.cvtColor(image, cv.COLOR_BGR2HSV))
    masks = {
        "blue": (h >= 87) & (h <= 113) & (s > 85) & (v > 47),
        "yellow": (h >= 13) & (h <= 31) & (s > 44) & (v > 115),
        "red": ((h <= 8) | (h >= 165)) & (s > 92) & (v > 54),
    }
    found = {}
    for name, mask in masks.items():
        clean = cv.morphologyEx(mask.astype(np.uint8), cv.MORPH_OPEN, np.ones((3, 3), np.uint8))
        candidates = []
        for contour in cv.findContours(clean, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_NONE)[0]:
            (x, y), dims, _ = cv.minAreaRect(contour)
            width, length = sorted(dims)
            if not 8 <= width <= 32 or length < max(60, 3.9*width):
                continue
            if cv.contourArea(contour) < .55*width*length:
                continue
            vx, vy, cx, cy = map(float, cv.fitLine(contour, cv.DIST_L2, 0, .01, .01).ravel())
            if abs(vy) < .58:
                continue
            dx = vx/vy
            u = cx+(midline-cy)*dx
            candidates.append(dict(x=round(u, 2), slope=round(dx, 4),
                                   width=round(width, 2), length=round(length, 2),
                                   center=[round(x, 2), round(y, 2)]))
        require(len(candidates) == 1, "No unique "+name+" barrel")
        found[name] = candidates[0]
    order = sorted(found, key=lambda k: found[k]['x'])
    for y in [midline - 35, midline, midline + 25]:
        xs = [found[k]['x'] + (y-midline)*found[k]['slope'] for k in order]
        require(min(np.diff(xs)) > 14, 'Overlapping pen axes')
    if top_down:
        for item in found.values():
            item["y"] = item.pop("x")
            item["center"].reverse()
    return order, found


def single_transfer(current, goal):
    """A single insertion is possible when the other two stay in relative order."""
    require(len(set(current)) == len(current) == 3 and sorted(current) == sorted(goal),
            'Need the same three unique colors')
    if list(current) == list(goal):
        return []
    options = []
    for color in current:
        if [k for k in current if k != color] == [k for k in goal if k != color]:
            options.append((color, goal.index(color)))
    return options


def yellow_next_to_red(hsv):
    """Segment a yellow barrel sharing a long straight edge with a red barrel.

    This is a color classifier for the close-up wrist image. The detector only
    returns yellow pixels and the thin color transition between the two barrels.
    """
    h, s, v = cv.split(hsv)
    yellow = (h >= 14) & (h <= 26) & (s > 62) & (v > 105)
    red = ((h <= 8) | (h >= 165)) & (s > 92) & (v > 54)
    kernel = np.ones((3, 3), np.uint8)
    candidates = []
    for color in (yellow, red):
        clean = cv.morphologyEx(color.astype(np.uint8), cv.MORPH_OPEN, kernel)
        valid = []
        for c in cv.findContours(clean, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_NONE)[0]:
            width, length = sorted(cv.minAreaRect(c)[1])
            if not 12 <= width <= 43 or length < max(90, 4.1 * width):
                continue
            if cv.contourArea(c) < .66 * width * length:
                continue
            vx, vy, *_ = cv.fitLine(c, cv.DIST_L2, 0, .01, .01).ravel()
            if abs(vy) < .89:
                continue
            pixels = cv.drawContours(np.zeros_like(h, dtype=np.uint8), [c], 0, 1, -1)
            valid.append((width, float(vx / vy), pixels.astype(bool) & color))
        if len(valid) != 1:
            return np.zeros_like(yellow)
        candidates.append(valid[0])
    (wy, sy, ym), (wr, sr, rm) = candidates
    if abs(sy - sr) > .09 or not .56 < wy / wr < 1.47:
        return np.zeros_like(yellow)
    rows = (ym.sum(axis=1) > wy * .6) & (rm.sum(axis=1) > wr * .6)
    if rows.sum() < 75:
        return np.zeros_like(yellow)
    left = np.argmax(ym[rows], axis=1)
    right = rm.shape[1] - 1 - np.argmax(rm[rows, ::-1], axis=1)
    gap = left - right
    if np.mean((gap >= 1) & (gap <= 10)) < .85:
        return np.zeros_like(yellow)
    # The wrist JPEG mixes red and yellow at their shared edge. Classify only
    # pixels bounded by both labels on the same scan line, in the blend range.
    y = np.flatnonzero(rows)
    x = np.arange(h.shape[1])[None, :]
    edge = (gap <= 10)[:, None] & (x >= right[:, None]) & (x < left[:, None])
    blend = (h[y] <= 15) & (s[y] > 80) & (v[y] > 65)
    ym[y] |= edge & blend
    return ym

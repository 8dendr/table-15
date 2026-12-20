"""Read three long colored barrels in an unmirrored arm-camera frame."""
import cv2 as cv
import numpy as np

from ..planner import Pause


def require(condition, message):
    if not condition:
        raise Pause(message)


def read_order(image):
    require(image is not None and image.shape == (240, 320, 3), "Need the wrist view")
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
            u = cx+(120-cy)*dx
            candidates.append(dict(x=round(u, 2), slope=round(dx, 4),
                                   width=round(width, 2), length=round(length, 2),
                                   center=[round(x, 2), round(y, 2)]))
        require(len(candidates) == 1, "No unique "+name+" barrel")
        found[name] = candidates[0]
    order = sorted(found, key=lambda k: found[k]['x'])
    for y in [85, 120, 145]:
        xs = [found[k]['x'] + (y-120)*found[k]['slope'] for k in order]
        require(min(np.diff(xs)) > 14, 'Overlapping pen axes')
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

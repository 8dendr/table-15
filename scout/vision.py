"""Fixed overhead camera for a flat, high-contrast, marked demo station."""

import argparse
import asyncio
import hashlib
import json
import math
import time
from collections import deque
from pathlib import Path

import cv2 as cv
import numpy as np

from . import candidates
from .calibration import EXAMPLE_CAMERA
from .errors import StationError

SCALE = 2  # rectified pixels per millimetre


def require(condition, message):
    if not condition:
        raise StationError(message)


def mask(hsv, bands):
    result = np.zeros(hsv.shape[:2], np.uint8)
    for low, high in bands:
        result |= cv.inRange(hsv, tuple(low), tuple(high))
    return result


def contours(image):
    return cv.findContours(image, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)[0]


def angle_error(a, b):
    return abs((a - b + 90) % 180 - 90)


class Vision:
    def __init__(self, config, snapshot):
        self.cfg = config
        self.snapshot = snapshot
        self.seen = deque(maxlen=24)
        self.lock = asyncio.Lock()
        self.side = None
        self.annotated_jpeg = None
        mixed = config.get("mixed")
        self.mixed = {} if mixed is True else mixed
        if self.mixed is False:
            self.mixed = None
        require(self.mixed is None or isinstance(self.mixed, dict), "Expected mixed settings")

    def _usb(self):
        # Open a fresh stream on each read rather than consuming a queued old frame.
        cap = cv.VideoCapture(int(self.cfg["camera"]))
        try:
            if "image_px" in self.cfg:
                w, h = self.cfg["image_px"]
                cap.set(cv.CAP_PROP_FRAME_WIDTH, w)
                cap.set(cv.CAP_PROP_FRAME_HEIGHT, h)
            for _ in range(self.cfg.get("warmup_frames", 5)):
                require(cap.grab(), "USB camera stream failed")
            return cap.retrieve()[1]
        finally:
            cap.release()

    async def _read(self):
        if self.cfg["source"] == "usb":
            return await asyncio.to_thread(self._usb)
        require(self.cfg["source"] == "rua", "Choose usb or rua as source")
        data = await self.snapshot(self.cfg["camera"])
        return cv.imdecode(np.frombuffer(data, dtype=np.uint8), cv.IMREAD_COLOR)

    async def _frame(self):
        started = time.monotonic()
        limit = self.cfg.get("timeout_s", 2)
        raw = await asyncio.wait_for(self._read(), limit)
        require(raw is not None and time.monotonic() - started <= limit, "Bad or slow frame")
        digest = hashlib.blake2s(raw).digest()
        require(digest not in self.seen, "Repeated camera frame, check the live feed")
        self.seen.append(digest)
        return raw

    def _plane(self, raw):
        """Registration and independent check points, including on reference images."""
        cfg = self.cfg
        w, h = cfg["image_px"]
        require(raw.shape[:2] == (h, w), "Camera resolution changed")
        p = np.array(cfg["markers"], np.float32)
        require(len(p) >= 5, "Need four calibration dots and an independent check dot")
        uv, world = p[:, :2].copy(), p[:, 2:].copy()
        require(
            cv.isContourConvex(uv[:4]) and cv.isContourConvex(world[:4]),
            "Order four outer dots around perimeter",
        )
        xmin, ymin, xmax, ymax = cfg["workspace_mm"]
        corners = [(xmin, ymin), (xmin, ymax), (xmax, ymax), (xmax, ymin)]
        require(
            all(cv.pointPolygonTest(world[:4], pt, False) >= 0 for pt in corners),
            "Calibration must enclose the whole workspace",
        )
        # A dark or displaced dot invalidates the calibration, never refit in motion.
        dots = mask(cv.cvtColor(raw, cv.COLOR_BGR2HSV), cfg["marker_hsv"])
        for u, v in uv:
            x, y = round(float(u)), round(float(v))
            require(12 <= x < w - 12 and 12 <= y < h - 12, "Dot outside image")
            blobs = [
                b
                for b in contours(dots[y - 12 : y + 13, x - 12 : x + 13])
                if cv.contourArea(b) >= 10
            ]
            require(len(blobs) == 1, "Missing or ambiguous registration dot")
            center, radius = cv.minEnclosingCircle(blobs[0])
            require(radius < 11 and math.dist(center, (12, 12)) <= 2, "Camera or station shifted")
        matrix = cv.getPerspectiveTransform(uv[:4], world[:4])
        actual = cv.perspectiveTransform(uv[None], matrix)[0]
        require(
            np.max(np.linalg.norm(actual - world, axis=1)) <= 1.5,
            "Check dot projects more than 1.5 mm from measured position",
        )
        # Rectified +x points right and +y down, so image angles are world angles.
        transform = (
            np.array([[SCALE, 0, -xmin * SCALE], [0, SCALE, -ymin * SCALE], [0, 0, 1]]) @ matrix
        )
        size = (round((xmax - xmin) * SCALE), round((ymax - ymin) * SCALE))
        return cv.warpPerspective(raw, transform, size), uv[:4]

    def _marker(self, hsv, xy, bands):
        x0, y0 = self.cfg["workspace_mm"][:2]
        found = []
        for blob in contours(mask(hsv, bands)):
            center, radius = cv.minEnclosingCircle(blob)
            pos = [x0 + center[0] / SCALE, y0 + center[1] / SCALE]
            if 1.5 <= radius / SCALE <= 9 and math.dist(xy, pos) <= 4:
                found.append(pos)
        return found[0] if len(found) == 1 else None

    def _box(self, hsv):
        box = self.cfg.get("box")
        if not box:
            return "absent", None, None
        base = self._marker(hsv, box["base"], box["base_hsv"])
        shut = self._marker(hsv, box["closed"], box["lid_hsv"])
        opened = self._marker(hsv, box["open"], box["lid_hsv"])
        inside = self._marker(hsv, box["inside"], box["inside_hsv"])
        require(
            base and bool(shut) != bool(opened) and bool(opened) == bool(inside),
            "Toolbox base, lid or interior marker uncertain",
        )
        return ("open" if opened else "closed"), base, opened or shut

    def _analyze(self, raw):
        plane, _ = self._plane(raw)
        hsv = cv.cvtColor(plane, cv.COLOR_BGR2HSV)
        state, base, handle = self._box(hsv)
        reference = cv.imread(self.cfg["references"][state])
        require(reference is not None, "Capture an empty reference for " + state)
        blank, _ = self._plane(reference)
        blank_state = self._box(cv.cvtColor(blank, cv.COLOR_BGR2HSV))[0]
        require(blank_state == state, "Wrong empty scene reference")
        delta = cv.absdiff(plane, blank).max(axis=2)
        fg = (delta >= self.cfg.get("contrast", 45)).astype(np.uint8) * 255
        kernel = np.ones((3, 3), np.uint8)
        fg = cv.morphologyEx(fg, cv.MORPH_CLOSE, kernel)
        lengths, widths = self.cfg["length_mm"], self.cfg["width_mm"]
        xmin, ymin = self.cfg["workspace_mm"][:2]
        pens, unknown = {}, []
        items, pen_rects = [], []
        bands = {k: mask(hsv, v) for k, v in self.cfg["colors"].items()}
        for blob in contours(fg):
            area = cv.contourArea(blob) / SCALE**2
            if area < 5:
                continue
            x, y, w, h = cv.boundingRect(blob)
            require(
                x > 0 and y > 0 and x + w < fg.shape[1] and y + h < fg.shape[0],
                "Object cut by workspace edge",
            )
            (u, v), (a, b), theta = cv.minAreaRect(blob)
            length, width = max(a, b) / SCALE, min(a, b) / SCALE
            center = [xmin + u / SCALE, ymin + v / SCALE]
            pose = center + [(theta + (90 if b > a else 0)) % 180]
            region = np.zeros_like(fg)
            cv.drawContours(region, [blob], -1, 255, cv.FILLED)
            pixels = region > 0
            matches = [k for k, m in bands.items() if np.mean(m[pixels] > 0) >= 0.75]
            if (
                lengths[0] <= length <= lengths[1]
                and widths[0] <= width <= widths[1]
                and area >= length * width * 0.75
                and len(matches) == 1
            ):
                color = matches[0]
                require(color not in pens, "Duplicate pen: " + color)
                pens[color] = pose
                pen_rects.append({"pose": pose, "length": length, "width": width})
            else:
                obstacle = center + [math.hypot(length, width) / 2]
                unknown.append(obstacle)
                if self.mixed is not None:
                    require(len(items) < 30, "Too much foreground. Check lighting and reference.")
                    items.append(
                        candidates.describe(
                            plane,
                            blob,
                            region,
                            fg,
                            pose,
                            length,
                            width,
                            area,
                            obstacle,
                            self.mixed,
                            SCALE,
                        )
                    )
        park_clear = False
        if state == "closed":
            left, bottom, right, top = self.cfg["box"]["park_mm"]
            u, v = self.cfg["box"]["open"]
            require(
                xmin <= left < u < right <= self.cfg["workspace_mm"][2]
                and ymin <= bottom < v < top <= self.cfg["workspace_mm"][3],
                "Parking area must contain the parked lid marker and fit the workspace",
            )
            park = fg[
                math.floor((bottom - ymin) * SCALE) : math.ceil((top - ymin) * SCALE),
                math.floor((left - xmin) * SCALE) : math.ceil((right - xmin) * SCALE),
            ]
            park_clear = cv.countNonZero(park) < 5 * SCALE**2
        result = {
            "pens": pens,
            "unknown": sorted(unknown),
            "box": state,
            "base": base,
            "handle": handle,
            "park_clear": park_clear,
        }
        if self.mixed is not None:
            candidates.label(items, pen_rects, self.mixed)
            result["candidates"] = items
            result["_annotated"] = candidates.annotate(plane, items, pens, (xmin, ymin), SCALE)
        return result

    def _inspect(self, raw, color):
        _, hull = self._plane(raw)
        x, y, w, h = self.cfg["inspection_px"]
        roi = np.array([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], np.float32)
        require(
            w > 0
            and h > 0
            and x >= 0
            and y >= 0
            and x + w <= raw.shape[1]
            and y + h <= raw.shape[0]
            and cv.intersectConvexConvex(roi, hull)[0] == 0,
            "Inspection patch must be in frame outside the calibrated table",
        )
        state = "closed" if self.cfg.get("box") else "absent"
        blank = cv.imread(self.cfg["references"][state])
        require(blank is not None, "Missing empty inspection reference")
        self._plane(blank)
        empty = cv.cvtColor(blank[y : y + h, x : x + w], cv.COLOR_BGR2HSV)
        require(
            all(np.mean(mask(empty, bands) > 0) < 0.15 for bands in self.cfg["colors"].values()),
            "Inspection patch resembles a pen in the empty scene",
        )
        hsv = cv.cvtColor(raw[y : y + h, x : x + w], cv.COLOR_BGR2HSV)
        scores = {k: np.mean(mask(hsv, v) > 0) for k, v in self.cfg["colors"].items()}
        patch = raw[y : y + h, x : x + w]
        change = cv.absdiff(patch, blank[y : y + h, x : x + w]).max(axis=2)
        if isinstance(color, dict):
            if not candidates.matches(color, color):
                return False
            distance = np.linalg.norm(patch / 255 - np.array(color["descriptor"][:3]), axis=2)
            return bool(
                np.mean((distance <= 0.17) & (change >= self.cfg.get("contrast", 45))) >= 0.8
            )
        if color is None:
            # Unknown colours or objects covering the patch also invalidate an empty result.
            return bool(
                (scores or self.mixed is not None)
                and not any(scores.values())
                and np.max(change) < self.cfg.get("contrast", 45)
            )
        return bool(scores[color] >= 0.7 and all(n < 0.15 for k, n in scores.items() if k != color))

    async def _pair(self, analyze):
        async with self.lock:
            results = []
            for i in range(2):
                if i:
                    await asyncio.sleep(0.08)
                raw = await self._frame()
                captured = time.time()
                results.append(await asyncio.to_thread(analyze, raw))
            return results[0], results[1], captured

    async def scan(self):
        self.annotated_jpeg = None
        a, b, captured = await self._pair(self._analyze)
        require(
            a["pens"].keys() == b["pens"].keys()
            and a["box"] == b["box"]
            and len(a["unknown"]) == len(b["unknown"]),
            "Scene changed during scan",
        )
        for name, (x, y, t) in a["pens"].items():
            u, v, r = b["pens"][name]
            require(math.hypot(x - u, y - v) <= 2 and angle_error(t, r) <= 3, "Moving pen")
        for k in ("base", "handle"):
            if a[k] is not None:
                require(math.dist(a[k], b[k]) <= 2, "Moving toolbox marker")
        if self.mixed is not None:
            require(
                candidates.consistent(a["candidates"], b["candidates"]),
                "Object changed during scan. Recheck layout and lighting.",
            )
            self.annotated_jpeg = b.pop("_annotated")
        else:
            for first, second in zip(a["unknown"], b["unknown"]):
                require(math.dist(first, second) <= 2, "Moving obstacle")
        b["park_clear"] = a["park_clear"] and b["park_clear"]
        return dict(b, captured=captured)

    async def verify_lift(self):
        """Side view is independent of the overhead plane calibration."""
        box = self.cfg["box"]
        lift = box.get("lift")
        require(lift, "No calibrated side view for automatic lift verification")
        require(
            (lift["source"], lift["camera"]) != (self.cfg["source"], self.cfg["camera"]),
            "Lift verification needs a separate side view",
        )
        require(
            math.dist(lift["raised_px"], lift["seated_px"]) > 20,
            "Side view cannot resolve lid displacement",
        )
        if self.side is None:
            self.side = Vision(lift, self.snapshot)

        def raised(raw):
            require(list(raw.shape[1::-1]) == lift["image_px"], "Side resolution changed")
            hsv = cv.cvtColor(raw, cv.COLOR_BGR2HSV)

            def count(at, bands):
                hits = 0
                for blob in contours(mask(hsv, bands)):
                    center, radius = cv.minEnclosingCircle(blob)
                    if 3 <= radius <= 18 and math.dist(at, center) <= 4:
                        hits += 1
                return hits

            return (
                count(lift["base_px"], box["base_hsv"]) == 1
                and count(lift["raised_px"], box["lid_hsv"]) == 1
                and count(lift["seated_px"], box["lid_hsv"]) == 0
            )

        first, second, _ = await self.side._pair(raised)
        return first and second

    async def verify_held(self, color):
        require(color in self.cfg["colors"], "Unknown expected pen colour")
        first, second, _ = await self._pair(lambda raw: self._inspect(raw, color))
        return first and second

    async def verify_empty(self):
        first, second, _ = await self._pair(lambda raw: self._inspect(raw, None))
        return first and second

    async def verify_object(self, candidate):
        require(
            self.mixed is not None and candidates.matches(candidate, candidate),
            "Expected an isolated, valid mixed candidate",
        )
        first, second, _ = await self._pair(lambda raw: self._inspect(raw, candidate))
        return first and second

    async def capture_reference(self, path, state=None):
        raw = await self._frame()
        if state:
            plane, _ = self._plane(raw)
            require(
                self._box(cv.cvtColor(plane, cv.COLOR_BGR2HSV))[0] == state,
                "Reference state mismatch",
            )

        def save():
            with Path(path).open("xb") as target:
                target.write(cv.imencode(".png", raw)[1].tobytes())

        await asyncio.to_thread(save)

    async def close(self):
        pass  # each USB read releases its own stream, RUA owned by caller


async def main():
    parser = argparse.ArgumentParser(description="Scout read-only camera calibration")
    parser.add_argument("station")
    parser.add_argument("--capture", help="Save a new local PNG, never overwrite")
    parser.add_argument("--annotate", help="Save one new local mixed-scene tagged JPEG")
    parser.add_argument("--state", choices=("open", "closed", "absent"))
    parser.add_argument("--side", action="store_true", help="Capture side calibration image")
    args = parser.parse_args()
    require(not (args.capture and args.annotate), "Choose either --capture or --annotate")
    station = json.loads(Path(args.station).read_text())
    require(
        station.get("calibration_source", "survey") in ("survey", "measured"),
        "Example disabled. Configure the actual camera in a private survey first.",
    )
    cfg = station["vision"]
    if args.side:
        require(args.capture and not args.state, "--side requires --capture without --state")
        cfg = cfg["box"]["lift"]
    require(cfg["camera"] != EXAMPLE_CAMERA, "Select the actual survey camera")
    rua = None
    if cfg["source"] == "rua":
        from .rua import Rua

        rua = Rua(station["rua"])
    try:
        if rua:
            await rua.start()
        vision = Vision(cfg, rua.snapshot if rua else None)
        if args.capture:
            await vision.capture_reference(args.capture, args.state)
        else:
            print(json.dumps(await vision.scan(), indent=2))
            if args.annotate:
                require(vision.annotated_jpeg, "Enable vision.mixed for tagged JPEG output")
                await asyncio.to_thread(save_jpeg, args.annotate, vision.annotated_jpeg)
    finally:
        if rua:
            await rua.close()


def save_jpeg(path, data):
    with Path(path).open("xb") as target:
        target.write(data)


if __name__ == "__main__":
    asyncio.run(main())

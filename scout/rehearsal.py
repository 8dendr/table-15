"""Offline overhead replay. Only synthetic pixels and planner decisions change."""

import asyncio
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2 as cv
import numpy as np

from . import planner
from .vision import Vision, require

BGR = {"blue": (255, 0, 0), "red": (0, 0, 255), "black": (20, 20, 20)}


def _frame(state, pens):
    # This scene is independent of the worksheet so misregistered dots fail the scan.
    image = np.full((640, 800, 3), 240, np.uint8)
    for dot in ((40, 560), (640, 560), (640, 60), (40, 60), (340, 60)):
        cv.circle(image, dot, 6, (0, 255, 255), -1)

    def pixel(x, y):
        return round(2 * x - 160), round(310 - 2 * y)

    cv.circle(image, pixel(369, -93), 7, (0, 255, 0), -1)  # stationary base
    cv.circle(image, pixel(328, -65 if state == "closed" else 69), 7, (255, 0, 255), -1)
    if state == "open":
        cv.circle(image, pixel(363, -37), 7, (255, 255, 0), -1)  # visible interior
    for color, (x, y, angle) in pens.items():
        corners = cv.boxPoints((pixel(x, y), (210, 20), -angle))
        cv.fillConvexPoly(image, corners.astype("int32"), BGR[color])
    return image


def rehearse(cfg) -> list[str]:
    """Run one self-contained simulated swap with a pen hidden under a lift-off lid."""
    with TemporaryDirectory() as directory:
        return asyncio.run(_replay(deepcopy(cfg), Path(directory)))


async def _replay(cfg, directory):
    layout = cfg["layout"]
    planner.validate_layout(layout, cfg)
    camera = cfg["vision"]
    # Vision's snapshot callback is injected locally. Never select its USB reader.
    camera.update(source="rua", camera="synthetic", references={})
    for state in ("closed", "open"):
        path = str(directory / f"{state}.png")
        require(cv.imwrite(path, _frame(state, {})), "Cannot write temporary reference")
        camera["references"][state] = path

    state = "closed"
    pens = {"red": [180, 40, 0], "blue": [180, 0, 0]}
    sequence = 0

    async def snapshot(_):
        nonlocal sequence
        sequence += 1
        image = _frame(state, pens)
        image[:12, :12] = (sequence, 0, 0)  # frame counter outside the workspace
        return cv.imencode(".png", image)[1].tobytes()

    vision = Vision(camera, snapshot)

    async def observe():
        scene = await vision.scan()
        require(
            scene["box"] == state and not scene["unknown"],
            "Unexpected toolbox or obstacle",
        )
        actual = scene["pens"]
        require(actual.keys() == pens.keys(), "Unexpected visible pens in replay")
        for color, expected in pens.items():
            require(
                planner.near(actual[color], expected, cfg),
                f"Unexpected {color} pen pose",
            )
        return scene

    scene = await observe()
    require(scene["park_clear"], "Lid parking area obstructed")
    lines = ["Synthetic start • red, blue, empty • toolbox closed, black hidden"]
    state = "open"
    pens["black"] = [328, -65, 0]
    scene = await observe()
    lines.append("Simulated lid removal • open box verified, black visible inside")

    order = sorted(layout, key=lambda color: -layout[color][1])
    slots = dict(zip(order, ("left", "middle", "right"), strict=True))
    locations = {"red": "left", "blue": "middle", "black": "toolbox"}
    for _ in range(8):
        move = planner.arrange(scene, layout, cfg)
        if move is None:
            require(
                all(
                    planner.near(scene["pens"][c], pose, cfg)
                    for c, pose in layout.items()
                ),
                "Planner finished before the target was verified",
            )
            return lines + [
                "Verified synthetic order (left to right) • " + ", ".join(order)
            ]
        color, destination = move
        target = "buffer" if destination == cfg["buffer"] else slots[color]
        pens[color] = destination
        scene = await observe()
        lines.append(f"{color} • {locations[color]} → {target} verified")
        locations[color] = target
    raise planner.Pause("Synthetic replay exceeded the transfer limit.")

import itertools
import unittest

from scout.planner import Pause

try:
    import cv2 as cv
    import numpy as np
    from scout.reach.vision import read_order, single_transfer
except ModuleNotFoundError as exc:
    if exc.name not in {"cv2", "numpy"}:
        raise
    cv = None

COLORS = {"blue": (155, 85, 10), "yellow": (68, 164, 206), "red": (35, 20, 164)}


@unittest.skipIf(cv is None, "Install requirements-vision.txt")
class WristTests(unittest.TestCase):
    def image(self, row):
        frame = np.full((240, 320, 3), 210, np.uint8)
        for x, color in zip([75, 154, 224], row):
            cv.line(frame, (x + 13, 43), (x - 14, 191), COLORS[color], 14)
        return frame

    def test_all_wrist_orders(self):
        for row in itertools.permutations(COLORS):
            order, barrels = read_order(self.image(row))
            self.assertEqual(order, list(row))
            self.assertLess(barrels[row[0]]["x"], barrels[row[1]]["x"])

    def test_missing_or_ambiguous(self):
        for row in [[], ["red", "blue"], ["red", "red", "blue"]]:
            with self.assertRaises(Pause):
                read_order(self.image(row))

    def test_goal(self):
        self.assertIn(("yellow", 1), single_transfer(["blue", "red", "yellow"], list(COLORS)))
        self.assertEqual(single_transfer(list(COLORS), list(COLORS)), [])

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

@unittest.skipIf(cv is None, "Install requirements-vision.txt")
class CloseViewTests(unittest.TestCase):
    def test_adjacent_edge_and_surroundings(self):
        from scout.reach.vision import yellow_next_to_red
        hsv = np.zeros((240, 320, 3), np.uint8)
        hsv[:195, 180:209] = [177, 180, 125]
        hsv[:195, 209:214] = [10, 122, 119]
        hsv[:195, 214:240] = [19, 107, 176]
        hsv[30:85, 85:122] = [10, 122, 119]
        result = yellow_next_to_red(hsv)
        self.assertTrue(result[53, 211])
        self.assertTrue(result[53, 224])
        self.assertFalse(result[:, :209].any())
        self.assertFalse(result[:, 240:].any())
        hsv[:195, 180:209] = 0
        self.assertFalse(yellow_next_to_red(hsv).any())

    def test_wide_or_unpaired_warm_object(self):
        from scout.reach.vision import yellow_next_to_red
        hsv = np.zeros((240, 320, 3), np.uint8)
        hsv[:195, 170:200] = [177, 180, 125]
        hsv[:195, 201:290] = [18, 110, 168]
        self.assertFalse(yellow_next_to_red(hsv).any())


@unittest.skipIf(cv is None, "Install requirements-vision.txt")
class HorizontalTests(unittest.TestCase):
    def test_all_orders_top_to_bottom(self):
        for row in itertools.permutations(COLORS):
            frame = np.full((240, 320, 3), 210, np.uint8)
            for y, color in zip([33, 104, 176], row):
                cv.line(frame, (43, y+7), (247, y-7), COLORS[color], 15)
            order, info = read_order(frame, top_down=True)
            self.assertEqual(order, list(row))
            self.assertLess(info[row[0]]["y"], info[row[1]]["y"])
            with self.assertRaises(Pause):
                read_order(frame)

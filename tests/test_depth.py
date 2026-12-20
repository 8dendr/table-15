import math
import unittest

from scout.depth import check_regions, measure, sample


class Frame:
    def __init__(self, n=1):
        self.n = n

    def get_depth_frame(self):
        return self

    def get_frame_number(self):
        return self.n

    def get_distance(self, x, y):
        if y == 19:
            return 0
        if x == 20:
            return 1.8
        return 0.75 if x < 100 else 0.70


class Stream:
    def __init__(self, frame=Frame):
        self.frame = frame
        self.n = 0

    def wait_for_frames(self, timeout):
        self.n += 1
        return self.frame(self.n)


class DepthTest(unittest.TestCase):
    def test_median_with_holes_and_outliers(self):
        result = measure(Stream(), (20, 20), (150, 20), 11)
        self.assertEqual(result, (750, 700, 50, 0))

    def test_repeated_frame(self):
        with self.assertRaisesRegex(ValueError, "repeated"):
            measure(Stream(lambda n: Frame(1)), (20, 20), (150, 20), 11)

    def test_validation(self):
        for uv, size in [((1, 5), 11), ((21, 22), 11), ((320, 240), 8), ((320, 240), 51)]:
            with self.assertRaises(ValueError):
                check_regions((20, 20), uv, size)

    def test_mixed_surfacing(self):
        with self.assertRaisesRegex(ValueError, "mixed"):
            sample(Frame(), (100, 80), 11)

    def test_missing_pixels(self):
        frame = Frame()
        for value in (0, -1, math.nan, math.inf):
            frame.get_distance = lambda x, y, v=value: v
            with self.assertRaisesRegex(ValueError, "missing"):
                sample(frame, (100, 80), 11)

    def test_shifting_depth(self):
        class Unsteady(Frame):
            def get_distance(self, x, y):
                return 0.72 if self.n % 2 else 0.70

        with self.assertRaisesRegex(ValueError, "unstable"):
            measure(Stream(Unsteady), (20, 20), (150, 20), 11)

"""Input selection tests with synthetic device descriptions."""

import unittest

from live import MIC, input_index


class SelectionTests(unittest.TestCase):
    def test_explicit_glasses_input(self):
        devices = [
            {"name": "Laptop", "max_input_channels": 1},
            {"name": MIC, "max_input_channels": 0},
            {"name": MIC, "max_input_channels": 2},
        ]
        self.assertEqual(input_index(devices), 2)

    def test_never_fall_back_to_another_mic(self):
        devices = [
            {"name": "Laptop", "max_input_channels": 1},
            {"name": MIC, "max_input_channels": 0},
        ]
        with self.assertRaisesRegex(RuntimeError, "XREAL mic unavailable"):
            input_index(devices)


if __name__ == "__main__":
    unittest.main()

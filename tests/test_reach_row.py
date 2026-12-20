from itertools import permutations
from unittest import TestCase

from scout.planner import Pause
from scout.reach.row import PREFERENCE, deliver, restore, tray, verified


class RowTests(TestCase):
    def test_scramble_restore_repeatedly(self):
        for order in permutations(PREFERENCE):
            state = tray()
            for target in [order, PREFERENCE, order, PREFERENCE]:
                for step in restore(state, target):
                    self.assertNotEqual(step.destination, 4)
                    self.assertEqual(restore(state, target)[0], step)
                    state = verified(state, step, step.expected(state))
                self.assertEqual(state, tray(target))

    def test_retrieve_return(self):
        for color in PREFERENCE:
            move = deliver(tray(), color)
            state = move.expected(tray())
            self.assertEqual(state[-1], color)
            with self.assertRaises(Pause):
                deliver(state, "yellow")
            self.assertEqual(restore(state)[0].expected(state), tray())

    def test_skips_and_failed_transfers(self):
        self.assertEqual(restore(tray()), [])
        with self.assertRaises(Pause):
            verified(tray(), deliver(tray(), "red"), tray())
        with self.assertRaises(Pause):
            restore(("red", "red", "blue", None, None))
        with self.assertRaises(Pause):
            deliver(tray(), "orange")

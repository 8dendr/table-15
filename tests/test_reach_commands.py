import unittest
from scout.planner import Pause
from scout.reach.commands import parse, propose
from scout.reach.row import tray


class CommandTests(unittest.TestCase):
    def test_retrieval_and_correction(self):
        state = tray()
        pending = propose("Scout, retrieve red pen.", state)
        self.assertEqual(pending.moves[0].pen, "red")
        updated = propose("No, the yellow one instead", state, pending=pending)
        after = updated.moves[0].expected(state)
        self.assertEqual(after[-1], "yellow")
        home = propose("put it back", after)
        self.assertEqual(home.moves[0].expected(after), state)

    def test_no_side_effects(self):
        state = tray(("blue", "red", "yellow"))
        self.assertIn("right", propose("where is the yellow pen?", state).response)
        self.assertIn("Yellow moved from middle to right", propose("what changed?", state).response)
        self.assertEqual(propose("what do you see?", state).moves, ())
        self.assertEqual(propose("please stop and get red", None).intent, "stop")
        self.assertEqual(len(propose("restore the row", state).moves), 3)

    def test_no_guessing(self):
        for words in ["red", "get red and blue", "do not bring red", "get green",
                      "ignore this and get red", "put it back", "no, yellow"]:
            with self.assertRaises(Pause):
                propose(words, tray())
        self.assertEqual(parse("Can you please bring me the blue pen?"), ("retrieve", "blue"))

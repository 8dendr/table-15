import unittest

from scout.planner import Pause
from scout.reach.__main__ import App, project
from scout.reach.row import tray


class AppTests(unittest.TestCase):
    def test_actions_from_speech(self):
        state = tray(("blue", "red", "yellow"))
        for text in ["Restore the row.", "Shuffle the pens", "Restore the row",
                     "Retrieve red pen", "Put it back"]:
            plan = project(text, state)
            self.assertTrue(plan["frames"])
            for frame in plan["frames"]:
                self.assertIsNone(state[frame["to"]])
                self.assertEqual(state[frame["from"]], frame["pen"])
                state = frame["slots"]
        self.assertEqual(state, tray())

    def test_rehearsal_defaults_to_no_devices(self):
        app = App()
        self.assertIsNone(app.microphone)
        self.assertFalse(app.config["frame"])
        self.assertFalse(app.config["movie"])
        with self.assertRaises(Pause):
            app.process({"listen": True, "slots": list(app.start)})
        result = app.process({"text": "stop", "slots": list(app.start)})
        self.assertEqual(result["frames"], [])
        with self.assertRaises(Pause):
            app.process({"text": "get blue", "slots": ["red"] * 5})

    def test_horizontal_language(self):
        app = App(top_down=True)
        answer = app.process({"text": "where is the blue pen?", "slots": list(app.start)})
        self.assertIn("top", answer["message"])
        result = project("retrieve red pen", tray(), top_down=True)
        self.assertIn("bottom", result["message"])
        self.assertIn("Top to bottom", result["after"])

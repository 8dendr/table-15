import unittest

from scout.brain.knowledge import MAX_STEPS, Knowledge, forget, teach


def event(change, *, id="a", ts=1, node="Alex"):
    return {**change, "id": id, "ts": ts, "node": node, "workspace": "team"}


class Learning(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.colors = ["blue", "red", "black"]

    def say(self, text):
        result = Knowledge(self.events, self.colors).interpret(text)
        if result["change"]:
            self.assertEqual(result["steps"], [])
            i = len(self.events) + 1
            self.events.append(event(result["change"], id=str(i), ts=i))
        return result

    def test_preference_and_correction(self):
        self.say("Remember that I use the red pen for marking homework.")
        for query in ("I am marking homework!", "I'm marking homework", "I’m marking homework"):
            plan = self.say(query)
            self.assertEqual(plan["steps"], ["get red"])
            self.assertEqual(plan["card_id"], "1")
        self.say("I use blue for marking homework")
        self.assertEqual(self.say("I am marking homework")["steps"], ["get blue"])
        self.assertEqual(len(Knowledge(self.events, self.colors).cards()), 1)
        self.say("forget marking homework")
        self.assertFalse(self.say("I am marking homework")["steps"])

    def test_signing(self):
        self.say("Remember that I always use the blue pen for signing documents.")
        self.assertEqual(self.say("I need to sign something")["steps"], ["get blue"])

    def test_alias_and_direct_request(self):
        self.say("Call the blue pen ocean")
        self.assertEqual(self.say("Get me ocean")["steps"], ["get blue"])
        self.assertEqual(self.say("Get the red one instead")["steps"], ["get red"])
        self.assertEqual(self.say("Actually, the red one instead")["steps"], ["get red"])
        self.assertFalse(self.say("call the red pen")["change"])
        self.assertEqual(self.say("put it back")["steps"], ["return"])
        self.assertEqual(self.say("arrange the pens")["steps"], ["arrange"])
        self.assertFalse(self.say("call red blue")["change"])
        self.assertFalse(self.say("get blue or red")["steps"])

    def test_favourite(self):
        self.say("Remember the black pen is my favourite.")
        self.assertEqual(self.say("Get my favorite pen")["steps"], ["get black"])
        self.say("Change my favourite pen to the red pen")
        self.assertEqual(self.say("My favorite pen")["steps"], ["get red"])
        self.assertIn("red pen", self.say("What's my favourite pen?")["reply"])
        self.assertFalse(self.say("what is my favorite pen")["steps"])
        self.say("forget my favourite")
        self.assertFalse(self.say("get my favorite pen")["steps"])

    def test_routine_steps_and_snapshot(self):
        self.say("call blue ocean")
        self.say("teach morning routine: arrange, get ocean, return")
        self.say("call red ocean")
        self.assertEqual(
            self.say("run my morning routine")["steps"], ["arrange", "get blue", "return"]
        )
        self.say("learn clean up: return then arrange")
        self.assertEqual(self.say("clean up")["steps"], ["return", "arrange"])
        self.assertFalse(self.say("teach morning routine: get red, quit")["change"])
        self.assertFalse(self.say("teach nested: run morning routine")["change"])
        self.assertFalse(self.say("teach invalid: get red, get green")["change"])
        self.say("forget morning routine")
        self.assertFalse(self.say("run morning routine")["steps"])

    def test_ambiguity(self):
        self.say("Call the blue pen ocean")
        self.say("Teach ocean: arrange, return")
        self.assertFalse(self.say("ocean")["steps"])
        self.assertFalse(self.say("forget ocean")["change"])
        self.assertEqual(self.say("run ocean")["steps"], ["arrange", "return"])
        self.assertEqual(self.say("get ocean")["steps"], ["get blue"])
        self.say("forget routine ocean")
        self.assertEqual(self.say("ocean")["steps"], ["get blue"])

    def test_configured_colors_only(self):
        self.colors = ["purple"]
        self.assertFalse(self.say("remember I use blue for grading")["change"])
        self.say("purple is for grading")
        self.assertEqual(self.say("I am grading")["steps"], ["get purple"])
        self.colors = ["blue"]
        self.assertFalse(self.say("I am grading")["steps"])

    def test_input_cannot_change_controller(self):
        for text in (
            "arm",
            "get blue then stop",
            "reset",
            "quit",
            "approve C1 eraser",
            "get blue\narm",
            "I do not want blue",
            "run diagnostics",
            None,
            0,
            "teach x: arm, status",
            "get blue && reset",
            "never get red",
            "call red stop",
        ):
            with self.subTest(text=text):
                result = self.say(text)
                self.assertFalse(result["steps"])
                self.assertIsNone(result["change"])

    def test_folding_and_isolation(self):
        e1 = event(teach("alias", "sky", ["get red"]), id="a")
        e2 = event(teach("alias", "sky", ["get blue"]), id="b", node="Sam")
        for sequence in ([e1, e2], [e2, e1], [e2, e1, e2]):
            k = Knowledge(sequence, self.colors)
            (card,) = k.cards()
            self.assertEqual(
                card,
                {
                    "kind": "alias",
                    "name": "sky",
                    "value": "blue pen",
                    "steps": ["get blue"],
                    "id": "b",
                    "node": "Sam",
                    "ts": 1,
                },
            )
            card["steps"].append("arm")
            self.assertEqual(k.interpret("get sky")["steps"], ["get blue"])
            deletion = event(forget(card), id="c")
            self.assertEqual(Knowledge([deletion, *sequence], self.colors).cards(), [])

    def test_untrusted_records(self):
        good = teach("alias", "mint", ["get blue"])
        hostile = [
            {},
            None,
            [],
            "not an event",
            event(good, ts=float("nan")),
            event(good, ts=True),
            event(good, ts="yesterday"),
            event(good, id=None),
            event({**good, "payload": dict(good["payload"], fn="arm")}),
            event({**good, "kind": "command"}),
            event({**good, "payload": None}),
        ]
        for field, values in (
            ("kind", [[], None, "exec"]),
            ("name", ["", ["no"], "run", "<script>"]),
            (
                "steps",
                [
                    [],
                    ["get magenta"],
                    ["get blue", "arm"],
                    ["arrange"],
                    "get blue",
                    ["get blue\nreset"],
                    ["get arm"],
                    [None],
                    [{}],
                ],
            ),
        ):
            for value in values:
                payload = {**good["payload"], field: value}
                hostile.append(event({**good, "payload": payload}))
        self.assertEqual(Knowledge(hostile, self.colors).cards(), [])

    def test_validates_bounded_changes(self):
        for steps in ([], ["arrange"] * (MAX_STEPS + 1), ["get red", "move 0 0 0"], ["get stop"]):
            with self.assertRaises(ValueError):
                teach("routine", "work", steps)
        with self.assertRaises(ValueError):
            teach("alias", "tide", ["return"])
        with self.assertRaises(ValueError):
            teach("alias", "stop", ["get red"])

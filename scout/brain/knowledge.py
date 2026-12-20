"""A portable vocabulary of pen requests. No network, robot, or executable actions."""

import math
import re

KINDS = ("alias", "preference", "routine")
MAX_STEPS = 12
FAVORITE = "favorite pen"
RESERVED = {
    "approve",
    "arm",
    "clear",
    "confirm",
    "disable",
    "disarm",
    "enable",
    "execute",
    "halt",
    "lift",
    "move",
    "quit",
    "reconcile",
    "record",
    "reset",
    "scan",
    "status",
    "stop",
    "teach",
    "unlock",
    "forget",
    "run",
    "get",
    "arrange",
    "return",
    "then",
    "instead",
    "not",
    "never",
    "or",
    "and",
}
PEN = r"(?:the |a |my )?([a-z]+)(?: pen| one)?"
PREFERENCE = r"(?:(?:i )?(?:always )?(?:use|prefer|like) )?" + PEN + r" (?:is )?for (.+)"


def _name(name):
    if not isinstance(name, str) or not 1 <= len(name) <= 64:
        raise ValueError("Use a short name of up to 64 characters.")
    name = " ".join(name.lower().split()).replace("favourite", "favorite")
    if not re.fullmatch(r"[a-z][a-z0-9]*(?:[ -][a-z0-9]+)*", name):
        raise ValueError("Choose a name made of English words, digits, spaces or hyphens.")
    if RESERVED.intersection(re.findall("[a-z]+", name)):
        raise ValueError("Choose a name without control words.")
    return name


def _key(kind, name):
    if kind not in KINDS:
        raise ValueError("Unknown memory type.")
    name = re.sub(r"^(?:the |my |a )", "", _name(name))
    if name in ("favorite", FAVORITE):
        if kind != "preference":
            raise ValueError("Favorite is reserved for a preference.")
        name = FAVORITE
    return kind, name


def teach(kind: str, name: str, steps: list[str]) -> dict:
    """Create a validated change, never a command to run on receipt."""
    kind, name = _key(kind, name)
    if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS:
        raise ValueError(f"Choose between 1 and {MAX_STEPS} steps.")
    for step in steps:
        if step in ("arrange", "return"):
            continue
        if not isinstance(step, str) or not re.fullmatch(r"get [a-z]{1,32}", step):
            raise ValueError("Only arrange, return and requests for one pen are supported.")
        _name(step[4:])
    if kind != "routine" and (len(steps) != 1 or not steps[0].startswith("get ")):
        raise ValueError("A preference or nickname must refer to exactly one pen.")
    return {"kind": "teach", "payload": {"kind": kind, "name": name, "steps": steps.copy()}}


def forget(card: dict) -> dict:
    """A tombstone removes this named memory on each replica."""
    kind, name = _key(card.get("kind"), card.get("name"))
    return {"kind": "forget", "payload": {"kind": kind, "name": name}}


def _result(reply, steps=(), change=None, card_id=None):
    return {"reply": reply, "steps": list(steps), "change": change, "card_id": card_id}


def _format(steps):
    return " → ".join(steps) if len(steps) > 1 else steps[0]


def _subject(text):
    return re.sub(r"^(?:my |the |a )", "", text)


class Knowledge:
    """Fold workspace-scoped events into cards. Plans require an explicit local request."""

    def __init__(self, events: list[dict], colors: list[str]):
        self.colors = {
            c
            for c in colors
            if isinstance(c, str) and re.fullmatch("[a-z]{1,32}", c) and c not in RESERVED
        }
        self._cards = {}
        latest = {}
        for e in events:
            # Never use a cloud payload as a command. Rebuild it from allowlisted fields.
            if not isinstance(e, dict) or e.get("kind") not in ("teach", "forget"):
                continue
            data, ts = e.get("payload"), e.get("ts")
            if (
                not isinstance(data, dict)
                or type(ts) not in (float, int)
                or not 0 <= ts <= 1e12
                or not math.isfinite(ts)
                or not all(isinstance(e.get(k), str) and e[k] for k in ("node", "id"))
            ):
                continue
            try:
                kind, name = key = _key(data.get("kind"), data.get("name"))
                expected = {"kind", "name"}
                if e["kind"] == "teach":
                    expected.add("steps")
                    steps = teach(kind, name, data.get("steps"))["payload"]["steps"]
                if set(data) != expected:
                    continue
            except ValueError:
                continue
            # Replicas can receive the same changes in different orders.
            stamp = (ts, e["id"])
            if key in latest and stamp <= latest[key]:
                continue
            latest[key] = stamp
            self._cards.pop(key, None)
            if e["kind"] == "forget" or not self._supported(steps):
                continue
            if name in self.colors or name.removesuffix(" pen") in self.colors:
                continue
            self._cards[key] = {
                "id": e["id"],
                "kind": kind,
                "name": name,
                "value": _format(steps) if kind == "routine" else steps[0][4:] + " pen",
                "steps": steps,
                "node": e["node"],
                "ts": ts,
            }

    def _supported(self, steps):
        return all(not s.startswith("get ") or s[4:] in self.colors for s in steps)

    def cards(self) -> list[dict]:
        ordered = sorted(self._cards.values(), key=lambda c: (c["ts"], c["id"]), reverse=True)
        return [{**c, "steps": c["steps"].copy()} for c in ordered]

    def _learn(self, kind, name, steps):
        try:
            change = teach(kind, name, steps)
        except ValueError as exc:
            return _result(str(exc))
        if not self._supported(steps):
            return _result("I don't know that pen. Choose " + ", ".join(sorted(self.colors)) + ".")
        name = change["payload"]["name"]
        if name.removesuffix(" pen") in self.colors:
            return _result("Choose a name that differs from the configured pen colors.")
        verb = "Updated" if (kind, name) in self._cards else "Learned"
        return _result(f"{verb} {name} — {_format(steps)}.", change=change)

    def _match(self, name, kind=None, operation="plan"):
        name = _subject(name)
        if name == "favorite":
            name = FAVORITE
        hits = [c for (k, n), c in self._cards.items() if n == name and (not kind or k == kind)]
        if len(hits) > 1:
            return _result("Several memories match. Specify the alias, preference or routine.")
        if not hits:
            return _result("I don't know that yet. Try “Call the blue pen ocean” or “Get blue”.")
        card = hits[0]
        if operation == "forget":
            return _result(f"Forgot {name}.", change=forget(card))
        if operation == "recall":
            return _result(f"{name.capitalize()} means {card['value']}.", card_id=card["id"])
        return _result(
            f"Using {name} — {_format(card['steps'])}.", card["steps"], card_id=card["id"]
        )

    def _plan(self, command):
        if command in ("arrange", "arrange the tray", "arrange the pens", "sort the pens"):
            return _result("Arrange the tray.", ["arrange"])
        if command in ("return", "put it back", "return it", "put the pen back"):
            return _result("Return the last item.", ["return"])
        if match := re.fullmatch(r"(?:run|start|do|play) (.+)", command):
            return self._match(match[1], "routine")
        if match := re.fullmatch(
            r"(?:i am |i'm |i need to |i want to |i am going to )(.+)", command
        ):
            task = match[1]
            if (
                task in ("sign something", "sign documents")
                and ("preference", task) not in self._cards
            ):
                task = "signing documents"
            return self._match(task, "preference")
        if match := re.fullmatch(r"(?:get|fetch|bring|give)(?: me)? (.+)", command):
            target = _subject(match[1]).removesuffix(" instead")
            if target in ("favorite", FAVORITE):
                return self._match(target, "preference")
            return self._pen(target)
        target = _subject(command.removeprefix("actually, ")).removesuffix(" instead")
        if target.removesuffix(" one").removesuffix(" pen") in self.colors:
            return self._pen(target)
        return self._match(command)

    def _pen(self, target):
        color = target.removesuffix(" one").removesuffix(" pen")
        if color in self.colors:
            return _result(f"Requested the {color} pen.", ["get " + color])
        return self._match(target, "alias")

    def interpret(self, text: str) -> dict:
        if (
            not isinstance(text, str)
            or not text.strip()
            or len(text) > 512
            or not text.isprintable()
        ):
            return _result("Use one short request.")
        command = " ".join(text.lower().split()).strip(".!?")
        command = command.replace("favourite", "favorite").replace("’", "'")
        command = command.removeprefix("please ").removesuffix(" please")
        if match := re.fullmatch(
            r"(?:forget|delete|remove) (?:(alias|preference|routine) )?(.+)", command
        ):
            return self._match(match[2], match[1], "forget")
        if match := re.fullmatch(r"(?:what is|what's|show|recall) (.+)", command):
            return self._match(match[1], operation="recall")

        if match := re.fullmatch(r"(?:teach|learn|save) ([^:]+): *(.+)", command):
            parts = re.split(r" *(?:, *(?:then )?|\bthen\b|\band then\b) *", match[2])
            if not 1 <= len(parts) <= MAX_STEPS:
                return _result(f"Use 1 to {MAX_STEPS} steps.")
            steps = []
            for part in parts:
                plan = self._plan(part)
                if len(plan["steps"]) != 1 or plan["card_id"] in {
                    c["id"] for c in self._cards.values() if c["kind"] == "routine"
                }:
                    return _result("No routine saved. Use arrange, get a known pen, or return.")
                steps.extend(plan["steps"])
            return self._learn("routine", match[1], steps)

        statement = re.sub(r"^remember (?:that )?", "", command)
        if match := re.fullmatch(r"call " + PEN + r" (.+)", statement):
            if match[2] in ("pen", "one"):
                return _result("Give that pen a nickname, such as ocean.")
            return self._learn("alias", match[2], ["get " + match[1]])
        favorite = re.fullmatch(
            r"(?:my favorite(?: pen)? is |(?:change|set) my favorite(?: pen)? to )" + PEN, statement
        ) or re.fullmatch(PEN + r" is my favorite(?: pen)?", statement)
        if favorite:
            return self._learn("preference", FAVORITE, ["get " + favorite[1]])
        if match := re.fullmatch(PREFERENCE, statement):
            return self._learn("preference", match[2], ["get " + match[1]])
        if command != statement:
            return _result(
                "Tell me which pen goes with a task, such as “I use red for marking homework”."
            )
        return self._plan(command)

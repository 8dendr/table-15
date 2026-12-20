"""Offline intent parsing and grounded responses for the Scout pen tray."""
import re
from dataclasses import dataclass

from ..planner import Pause
from .row import PREFERENCE, SLOTS, Transfer, deliver, restore, validate

PEN = r"(?:the |a |my )?(blue|red|yellow)(?: pen| one)?"


@dataclass(frozen=True)
class Request:
    intent: str
    response: str
    moves: tuple[Transfer, ...] = ()


def parse(words):
    text = " ".join(words.lower().strip(" .!,?").split())
    if re.search(r"\b(stop|cancel|halt|freeze|wait)\b", text):
        return "stop", None
    text = re.sub(r"^(?:hey )?(?:scout|astra)[, ]+", "", text)
    text = re.sub(r"^(?:can you |could you )?(?:please )?", "", text)
    text = re.sub(r"[,]? please$", "", text)
    for intent, pattern in (
        ("where", r"(?:where's|where is|find|locate) " + PEN),
        ("retrieve", r"(?:retrieve|bring|hand|get|fetch|pick up|give)(?: me)? " + PEN),
        ("correct", r"(?:no,? |actually,? |i meant )" + PEN + r"(?: instead)?"),
        ("changes", r"(?:what(?:'s| has)? (?:moved|changed)|what is different)"),
        ("describe", r"(?:describe (?:the |my )?(?:tray|row|desk)|what do you see|status)"),
        ("return", r"(?:put it back|return (?:it|the pen)|put the pen back)"),
        ("restore", r"(?:restore|reset|arrange|sort|tidy)(?: (?:the |my )?(?:pens|tray|row|desk|order))?"),
        ("shuffle", r"(?:shuffle|jumble) (?:the )?(?:pens|row)"),
    ):
        match = re.fullmatch(pattern, text)
        if match:
            return intent, match[1] if match.groups() else None
    raise Pause("I didn't catch one clear request. Try ‘Where is the red pen?’")


def describe(slots):
    validate(slots)
    row = ", ".join(v or "empty" for v in slots[:3])
    extra = "".join(f" The {SLOTS[i]} has {slots[i]}." for i in (3, 4) if slots[i])
    return f"Left to right, {row}." + extra


def propose(words, slots, preference=PREFERENCE, *, pending=None):
    """A proposal can't change the board. Only observed results may update it."""
    intent, color = parse(words)
    if intent == "stop":
        return Request(intent, "Stop requested. Cancel pending moves.")
    validate(slots)
    if intent == "where":
        place = SLOTS[slots.index(color)]
        return Request(intent, f"The {color} pen is in the {place} position.")
    if intent == "describe":
        return Request(intent, describe(slots))
    if intent == "changes":
        delta = [f"{c.capitalize()} moved from {SLOTS[i]} to {SLOTS[slots.index(c)]}."
                 for i, c in enumerate(preference) if slots[i] != c]
        return Request(intent, " ".join(delta) or "All three pens are where you like them.")
    if intent == "correct" and (not pending or pending.intent not in ("retrieve", "correct")):
        raise Pause("There is no pending pen request to correct.")
    if intent in ("retrieve", "correct"):
        move = deliver(slots, color)
        return Request(intent, f"Bring {color} from {SLOTS[move.source]} to the output tray.", (move,))
    if intent == "return":
        if not slots[-1]:
            raise Pause("The output tray is empty.")
        color = slots[-1]
        if slots[preference.index(color)]:
            raise Pause("The usual spot is taken. Ask to restore the row.")
        move = Transfer(color, 4, preference.index(color))
        return Request(intent, f"Return {color} to the {SLOTS[move.destination]}.", (move,))
    if intent == "shuffle":
        if any(slots[3:]):
            raise Pause("Restore the row first.")
        target = (slots[0], slots[2], slots[1])
    else:
        target = preference
    path = tuple(restore(slots, target))
    if not path:
        return Request(intent, "The row already matches your preference.")
    return Request(intent, f"Arrange {', '.join(target)} in {len(path)} moves.", path)

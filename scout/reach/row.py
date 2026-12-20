"""One transfer at a time for Scout's three-color row. No device imports."""
from collections import deque
from dataclasses import dataclass

from ..planner import Pause

PREFERENCE = ("blue", "yellow", "red")
SLOTS = ("left", "middle", "right", "spare", "output")


@dataclass(frozen=True)
class Transfer:
    pen: str
    source: int
    destination: int

    def describe(self):
        return f"{self.pen} from {SLOTS[self.source]} to {SLOTS[self.destination]}"

    def expected(self, before):
        validate(before)
        if (self.source not in range(5) or self.destination not in range(5)
                or before[self.source] != self.pen or self.pen not in PREFERENCE
                or before[self.destination] is not None):
            raise Pause("Rescan. The proposed move does not match the observed slots.")
        after = list(before)
        after[self.source] = None
        after[self.destination] = self.pen
        return tuple(after)


def validate(slots):
    if len(slots) != 5 or any(slots.count(k) != 1 for k in PREFERENCE) or slots.count(None) != 2:
        raise Pause("I need one of each pen and two known empty spaces.")


def tray(order=PREFERENCE):
    result = (*order, None, None)
    validate(result)
    return result


def restore(slots, order=PREFERENCE):
    """Shortest slot plan. Reserve the output for delivery. Observe after each pick."""
    validate(slots)
    goal = tray(order)
    todo = deque([(tuple(slots), [])])
    seen = {tuple(slots)}
    while todo:
        state, path = todo.popleft()
        if state == goal:
            return path
        for i, pen in enumerate(state):
            if pen is None or pen == goal[i]:
                continue
            for j in (goal.index(pen), 3):
                if state[j] is not None:
                    continue
                move = Transfer(pen, i, j)
                nxt = move.expected(state)
                if nxt not in seen:
                    seen.add(nxt)
                    todo.append((nxt, path + [move]))
    raise Pause("I couldn't find a free destination.")


def deliver(slots, pen):
    validate(slots)
    if pen not in PREFERENCE or slots[4] is not None:
        raise Pause("Check the pen color and empty the output first.")
    return Transfer(pen, slots.index(pen), 4)


def verified(before, move, observed):
    if move.expected(before) != tuple(observed):
        raise Pause("The pen did not arrive alone in the expected slot. Rescan.")
    return tuple(observed)

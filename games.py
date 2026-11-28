"""Mini-games as plain logic (no screen code), so they're easy to test."""

import random


class CatchGame:
    """Carrots (and a few rotten ones) fall; move the rabbit to catch them.

    Coordinates: x is a column in the play field, y is a row (0 = top).
    An item is caught or missed when it reaches the bottom row.
    """

    DURATION = 125        # steps (15 seconds at the app's frame rate)
    FALL_SPEED = 0.35     # rows per step
    MOVE = 2              # columns per key press

    def __init__(self, width, height, rabbit_width, rng=random):
        self.width, self.height, self.rw = width, height, rabbit_width
        self.rng = rng
        self.px = (width - rabbit_width) // 2
        self.items = []   # [x, y, kind]  kind: "c" carrot, "x" rotten
        self.events = []  # (kind, x) for the screen to react to: "good", "bad" (caught) or "miss" (a carrot)
        self.score = 0
        self.steps = 0

    @property
    def done(self):
        return self.steps >= self.DURATION

    @property
    def seconds_left(self):
        return max(0, round((self.DURATION - self.steps) * 0.12))

    def move(self, direction):
        limit = max(0, self.width - self.rw)
        self.px = min(limit, max(0, self.px + direction * self.MOVE))

    def step(self):
        if self.done:
            return
        self.steps += 1
        if self.rng.random() < 0.18 and len(self.items) < 8:
            kind = "x" if self.rng.random() < 0.25 else "c"
            self.items.append([self.rng.randint(0, self.width - 1), 0.0, kind])
        remaining = []
        for item in self.items:
            item[1] += self.FALL_SPEED
            if item[1] < self.height - 1:
                remaining.append(item)
            elif self.px <= item[0] < self.px + self.rw:        # reached the rabbit
                self.score = max(0, self.score + (1 if item[2] == "c" else -2))
                self.events.append(("good" if item[2] == "c" else "bad", item[0]))
            elif item[2] == "c":
                self.events.append(("miss", item[0]))
        self.items = remaining


class PawGame:
    """She hides a treat in one paw; guess which. Three rounds of pure luck; counts correct guesses."""

    ROUNDS = 3

    def __init__(self, rng=random):
        self.rng = rng
        self.round = 0
        self.wins = 0
        self.hidden = rng.choice("lr")
        self.last = None          # (guess, answer, correct) from the previous round

    @property
    def done(self):
        return self.round >= self.ROUNDS

    def guess(self, side):
        if self.done:
            return False
        correct = side == self.hidden
        self.last = (side, self.hidden, correct)
        self.wins += correct
        self.round += 1
        self.hidden = self.rng.choice("lr")
        return correct

class MemoryGame:
    """Memory hops: she hops between four spots; repeat the pattern. Each round adds one hop.

    Spots are 0-3. Watch while phase is "show" (`lit` is the spot to light up),
    then repeat the pattern while phase is "input". One mistake ends the game.
    """

    SPOTS = 4
    MAX_ROUNDS = 6
    HOP_STEPS = 8         # steps per hop while showing (the last two are dark)
    LIT_STEPS = 6

    def __init__(self, rng=random):
        self.rng = rng
        self.sequence = [rng.randint(0, self.SPOTS - 1) for _ in range(2)]
        self.phase = "show"      # show, input, done
        self.rounds = 0          # patterns repeated correctly
        self.pos = 0
        self.tick = 0

    @property
    def done(self):
        return self.phase == "done"

    @property
    def lit(self):
        if self.phase != "show":
            return None
        index, offset = divmod(self.tick, self.HOP_STEPS)
        if index < len(self.sequence) and offset < self.LIT_STEPS:
            return self.sequence[index]
        return None

    def step(self):
        if self.phase != "show":
            return
        self.tick += 1
        if self.tick >= len(self.sequence) * self.HOP_STEPS:
            self.phase, self.pos = "input", 0

    def press(self, spot):
        """Returns True/False for right/wrong, or None if it isn't time to answer."""
        if self.phase != "input" or not 0 <= spot < self.SPOTS:
            return None
        if spot != self.sequence[self.pos]:
            self.phase = "done"
            return False
        self.pos += 1
        if self.pos == len(self.sequence):
            self.rounds += 1
            if self.rounds >= self.MAX_ROUNDS:
                self.phase = "done"
            else:
                self.sequence.append(self.rng.randint(0, self.SPOTS - 1))
                self.phase, self.tick = "show", 0
        return True


class SeekGame:
    """Hide and seek: she's hiding at one of four spots in the yard. Three guesses.

    Her favorite spot (an index 0-3, or None) is where she's most likely to be.
    """

    SPOTS = ("the tunnel", "the hay bale", "the bush", "the log pile")
    GUESSES = 3
    FAVORITE_WEIGHT = 3

    def __init__(self, favorite=None, rng=random):
        weights = [self.FAVORITE_WEIGHT if i == favorite else 1 for i in range(len(self.SPOTS))]
        roll = rng.random() * sum(weights)
        self.hidden = len(weights) - 1
        for i, weight in enumerate(weights):
            roll -= weight
            if roll <= 0:
                self.hidden = i
                break
        self.tried = []
        self.found = False

    @property
    def done(self):
        return self.found or len(self.tried) >= self.GUESSES

    @property
    def points(self):
        return self.GUESSES + 1 - len(self.tried) if self.found else 0

    def guess(self, spot):
        """Returns True if she was there. Repeats and out-of-range spots are ignored."""
        if self.done or spot in self.tried or not 0 <= spot < len(self.SPOTS):
            return False
        self.tried.append(spot)
        self.found = spot == self.hidden
        return self.found


class MoleGame:
    """Moles pop up at four holes; press the matching number before they duck away."""

    HOLES = 4
    DURATION = 150        # steps (18 seconds at the app's frame rate)
    MAX_UP = 2

    def __init__(self, rng=random):
        self.rng = rng
        self.up = {}          # hole -> steps left before it ducks away
        self.events = []      # (kind, hole) for the screen: "hit", "miss" (empty hole) or "escape"
        self.score = 0
        self.steps = 0

    @property
    def done(self):
        return self.steps >= self.DURATION

    @property
    def seconds_left(self):
        return max(0, round((self.DURATION - self.steps) * 0.12))

    def step(self):
        if self.done:
            return
        self.steps += 1
        self.events += [("escape", h) for h, t in self.up.items() if t <= 1]
        self.up = {h: t - 1 for h, t in self.up.items() if t > 1}
        free = [h for h in range(self.HOLES) if h not in self.up]
        if free and len(self.up) < self.MAX_UP and self.rng.random() < 0.25:
            self.up[self.rng.choice(free)] = self.rng.randint(9, 15)

    def whack(self, hole):
        """Returns True for a hit. Hitting an empty hole costs a point."""
        if self.done or not 0 <= hole < self.HOLES:
            return False
        if hole in self.up:
            del self.up[hole]
            self.score += 1
            self.events.append(("hit", hole))
            return True
        self.score = max(0, self.score - 1)
        self.events.append(("miss", hole))
        return False


class HiLoGame:
    """Higher or lower: guess whether the next number (1-10) is higher or lower. A tie counts as right."""

    ROUNDS = 5
    HIGH = 10

    def __init__(self, rng=random):
        self.rng = rng
        self.current = rng.randint(1, self.HIGH)
        self.round = 0
        self.wins = 0
        self.last = None      # (guess, previous number, new number, correct)

    @property
    def done(self):
        return self.round >= self.ROUNDS

    def guess(self, side):
        """side is "h" or "l". Returns whether the guess was right."""
        if self.done or side not in ("h", "l"):
            return False
        new = self.rng.randint(1, self.HIGH)
        correct = new >= self.current if side == "h" else new <= self.current
        self.last = (side, self.current, new, correct)
        self.current = new
        self.round += 1
        self.wins += correct
        return correct

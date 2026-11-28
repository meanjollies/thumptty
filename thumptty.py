#!/usr/bin/env python3
"""Animated terminal rabbit. Game logic is in pet.py; this file is the screen.

Keys:  f feed   p play   c clean   t cuddle   s sleep/wake   r treat   m medicine
       b shop   w change hat   i about/collection   h history   q quit
(On Windows: pip install windows-curses)
"""

import curses
import json
import locale
import math
import os
import random
import textwrap
import time
from collections import Counter, deque

import games as G
import pet as P

FRAME_S = 0.12      # animation frame length
SCENE_H = 9
TOP = 3             # first row of the scene
GROUND = TOP + SCENE_H - 1
STATS_ROW = TOP + SCENE_H + 1
MSG_ROW = STATS_ROW + 6
HELP_ROW = MSG_ROW + 1
MIN_COLS, MIN_ROWS = 58, HELP_ROW + 2
AWAY_GAP_S = 10 * 60        # a gap this long between ticks (e.g. laptop sleep) counts as an absence
IDLE_AWAY_S = 30 * 60       # so does this long without a key press (app left open)

FACES = {"happy": "^.^", "okay": "o.o", "unhappy": ";.;",
         "sick": "~.~", "sleeping": "-.-", "gone": "x.x"}
ANIM_FACES = {"binky": "^.^", "heart": "^.^", "wash": ">.<", "thump": ">.<", "flop": "^.^",
              "sad": ";.;", "tremble": ";.;", "groom": ">.<", "stretch": "-.-"}
ANIM_LENGTH = {"eat": 20, "binky": 16, "wash": 18, "heart": 14, "thump": 8, "flop": 28,
               "sad": 16, "tremble": 24, "groom": 18, "stretch": 22, "wiggle": 10}
IDLE_ANIMS = ("wiggle", "groom", "stretch")
COLORS = {"green": 1, "yellow": 2, "cyan": 3, "red": 4, "magenta": 5, "white": 6}
EARS = {"normal": "(\\_/)", "lop": "(\\_\\)"}
DROOPY_EARS = "(/_\\)"
HAT_ART = {"bow": ("><", "magenta"), "party hat": ("/\\", "yellow"),
           "flower crown": ("@*@", "magenta"), "top hat": ("[_]", "white"),
           "seasons wreath": ("oOo", "green"), "treasure circlet": ("^v^", "yellow")}

# Yard art, all 9 columns wide: the tunnel, bush and log are 3 rows tall, the hay bale 2.
TUNNEL_ART = [" .-'''-. ", "/ .---. \\", "|_|   |_|"]
HAY_ART = [" ,-===-, ", "[#######]"]
BUSH_ART = [" .@@@@. ", "@@@@@@@@", "  '||'  "]
LOG_ART = ["         ", " .--.--. ", "(__o__o_)"]
SEEK_ART = ((TUNNEL_ART, "white"), (HAY_ART, "yellow"), (BUSH_ART, "green"), (LOG_ART, "yellow"))
MOON_ART = [" _. ", "(  `", " `-'"]
TUNNEL_AT, HAY_AT, LOST_TOY_AT = 0.30, 0.68, 0.90     # where things sit in the yard (fraction of the width)
TRANS_FRAMES = 6            # length of the wipe between the hutch and a menu or game
SEEK_REVEAL = 30            # how long she's shown after hide and seek ends
STAT_KEYS = ("hunger", "happiness", "energy", "cleanliness", "health")

_MIRROR = str.maketrans("()/\\<>", ")(\\/><")


# ---------- drawing helpers ----------

def sprite(stage, face, twitch=False, ears="normal", pose=None):
    """pose: None, "crouch" (ears flat), "droop" (sad ears), "loaf" or "stretch" (older rabbits only)."""
    top = EARS[ears]
    if pose == "droop" and ears == "normal":
        top = DROOPY_EARS
    elif pose == "crouch":
        top = top.replace("\\", "-").replace("/", "-")
    if twitch == "r":                       # flick the right ear instead of the left
        i = max(top.rfind("/"), top.rfind("\\"))
        if i >= 0:
            top = top[:i] + "|" + top[i + 1:]
    elif twitch:
        top = top.replace("\\", "|", 1)
    head = [top, f"({face})"]
    if stage == "kit":
        return head
    pad = " " if stage == "adult" else ""
    if pose == "loaf":
        return [pad + top, pad + head[1], pad + "(___)"]
    if pose == "stretch":
        return [pad + top, pad + head[1], 'c(")=====(")' if stage == "adult" else '(")=====(")']
    if stage == "juvenile":
        return head + ['(")(")']
    return [pad + head[0], pad + head[1], 'c(")(")']


def flopped(face):
    return ["~(" + face + ")====c", '   ""  "" ']


def mirror(lines):
    w = max(len(l) for l in lines)
    return [l.ljust(w)[::-1].translate(_MIRROR) for l in lines]


def put(scr, y, x, s, attr=0):
    rows, cols = scr.getmaxyx()
    if y < 0 or y >= rows or x >= cols:
        return
    if x < 0:
        s, x = s[-x:], 0
    s = s[: cols - x]
    if s:
        try:
            scr.addstr(y, x, s, attr)
        except curses.error:
            pass  # writing the bottom-right cell raises; harmless


def init_colors():
    try:
        curses.start_color()
        curses.use_default_colors()
        for i, c in enumerate([curses.COLOR_GREEN, curses.COLOR_YELLOW, curses.COLOR_CYAN,
                               curses.COLOR_RED, curses.COLOR_MAGENTA, curses.COLOR_WHITE], 1):
            curses.init_pair(i, c, -1)
        return True
    except curses.error:
        return False


class Wanderer:
    """Hopping-around behavior, shared by the pet and her friend."""

    def __init__(self, x, rng):
        self.x, self.dir = float(x), 1
        self.mode, self.idle = "idle", rng.randint(5, 30)
        self.target, self.walk_c, self.hop = float(x), 0, 0
        self.squash = False      # crouching before a hop or landing from one

    def update(self, width, sw, rng, lazy=False, eager=False, pref=None):
        maxx = max(2, width - sw - 3)
        self.x = min(max(self.x, 1), maxx)
        if self.mode == "idle":
            self.hop, self.squash = 0, False
            self.idle -= 1
            if self.idle <= 0:
                lo, hi = (60, 120) if lazy else (10, 35) if eager else (20, 60)
                self.idle = rng.randint(lo, hi)
                goal = pref if pref is not None and rng.random() < 0.5 else rng.randint(2, maxx)
                self.target = min(max(goal, 2), maxx)
                if abs(self.target - self.x) > 3:
                    self.mode, self.walk_c = "walk", 0
                    self.dir = 1 if self.target > self.x else -1
        else:
            phase = self.walk_c % 4          # hop cycle: ground, up, up, ground
            self.walk_c += 1
            self.hop = 1 if phase in (1, 2) else 0
            self.squash = phase == 3 or (phase == 0 and self.walk_c == 1)
            if phase in (1, 2):
                self.x += self.dir
            if (self.dir > 0 and self.x >= self.target) or (self.dir < 0 and self.x <= self.target):
                self.mode, self.hop, self.squash = "idle", 0, False
                self.idle = rng.randint(15, 50)


# ---------- the scene ----------

class Scene:
    def __init__(self, pet, use_color=False):
        self.pet = pet
        self.use_color = use_color
        self.rng = random.Random()
        self.w = 80
        self.tick = 0
        self.me = Wanderer(2, self.rng)
        self.fw = None                      # the friend's Wanderer, once she exists
        self.anim = None                    # (name, t, duration)
        self.parts = []                     # [x, y, char, ttl, vy, color, vx]
        self.msg, self.msg_ttl, self.msg_is_note = "", 0, False
        self.queue = deque()                # notes waiting to be shown: (text, ttl)
        self.show_hist = False
        self.overlay = None                 # None, shop, about, play, catch, paws, memory, seek, moles, hilo
        self.game, self.game_msg = None, ""
        self.shop_msg = ""
        self.cool = 0                       # cooldown for foot-thumping
        self.cloud_x = 4.0
        self.hide = 0                       # frames left hiding in the tunnel
        self.errand = None                  # [target x, what to do there, started] she's trotting off to do
        self.bolt = None                    # [x, frames left] a lightning bolt
        self.butterfly = None               # [x, base row, direction, frames left]
        self.parcel = None                  # [x, row, frames left]
        self.trans = 0                      # frames left in the wipe between hutch and menu
        self.last_overlay = None
        self.snow = 0.0                     # snow slowly piles up in the yard while it snows
        self.prev_stats = {k: pet[k] for k in STAT_KEYS}
        self.deltas = {}                    # stat -> [change, frames left]: the +/- shown beside its bar
        self.mem_x, self.mem_target, self.mem_hop, self.mem_face = 0.0, None, 0, "o.o"
        self.reveal = 0                     # frames left showing where she was hiding
        P.EFFECTS.clear()
        self.season, self.weather = P.conditions()
        self.greet = pet["trust"] >= 25 and pet["alive"] and not pet["sleeping"]
        self.grass = [self.rng.choice('""\',.') for _ in range(400)]
        self.stars = [(self.rng.random(), self.rng.random()) for _ in range(16)]

    # --- small utilities ---
    def attr(self, color=None, bold=False):
        a = curses.A_BOLD if bold else 0
        if self.use_color and color:
            a |= curses.color_pair(COLORS[color])
        return a

    def say(self, text, ttl=70):
        """Show right away (replies to key presses). An interrupted note is shown again later."""
        if self.msg_ttl > 0 and self.msg_is_note:
            self.queue.appendleft((self.msg, max(self.msg_ttl, 30)))
        self.msg, self.msg_ttl, self.msg_is_note = text, ttl, False

    def note(self, text, ttl=100):
        """Queue something that happened on its own; notes are shown one at a time."""
        self.queue.append((text, ttl))

    def _next_msg(self):
        if self.msg_ttl <= 0 and self.queue:
            (self.msg, self.msg_ttl), self.msg_is_note = self.queue.popleft(), True

    def sprite_size(self):
        lines = sprite(self.pet["stage"], "o.o")
        return max(len(l) for l in lines), len(lines)

    def add_part(self, x, y, ch, color, vy=-0.3, ttl=10, vx=0.0):
        self.parts.append([x, y, ch, ttl, vy, color, vx])

    def spawn(self, ch, color, vy=-0.3, ttl=10, spread=3.0, dy=0.0):
        sw, sh = self.sprite_size()
        x = self.me.x + sw / 2 + self.rng.uniform(-spread, spread)
        self.add_part(x, GROUND - sh - self.me.hop + dy, ch, color, vy, ttl)

    def is_night(self):
        h = time.localtime().tm_hour
        return self.pet["sleeping"] or h >= 21 or h < 6

    def start_anim(self, name):
        self.anim = (name, 0, ANIM_LENGTH[name])
        self.errand, self.hide = None, 0
        self.me.mode, self.me.hop, self.me.squash = "idle", 0, False

    def confetti(self, count=36):
        for _ in range(count):
            self.add_part(self.rng.randint(1, max(2, self.w - 2)), TOP + self.rng.randint(0, 2),
                          self.rng.choice("*+o~."), self.rng.choice(list(COLORS)),
                          vy=self.rng.uniform(0.2, 0.5), ttl=self.rng.randint(14, 24),
                          vx=self.rng.uniform(-0.3, 0.3))

    def react(self, good, bad=False):
        """How she feels about how a game went."""
        if good:
            self.start_anim("binky")
            self.confetti()
        elif bad:
            self.start_anim("sad")

    # --- input ---
    def handle_key(self, key):
        """Returns True if the user wants to quit."""
        c = chr(key).lower() if 0 <= key < 256 else ""
        if self.overlay:
            self._overlay_key(key, c)
            return False
        if c == "q":
            return True
        p = self.pet
        if c == "h":
            self.show_hist = not self.show_hist
        elif c == "i":
            self.overlay = "about"
        elif not p["alive"]:
            pass
        elif c == "b":
            self.overlay, self.shop_msg = "shop", ""
        elif c == "p":
            why = P.can_play(p)
            if why:
                self.say(why)
            else:
                self.overlay = "play"
        elif c in P.ACTIONS:
            self._do(P.ACTIONS[c](p))
        return False

    def _do(self, result):
        msg, anim = result
        self.say(msg)
        if anim:
            self.start_anim(anim)
        if self.pet["sleeping"]:
            self.anim, self.me.mode, self.me.hop = None, "idle", 0

    def _overlay_key(self, key, c):
        p, ov = self.pet, self.overlay
        if ov == "about":
            self.overlay = None
        elif ov == "shop":
            if c in ("b", "q") or key == 27:
                self.overlay = None
            elif c.isdigit():
                idx = 9 if c == "0" else int(c) - 1
                if idx < len(P.SHOP_ORDER):
                    self.shop_msg = P.buy(p, P.SHOP_ORDER[idx])
        elif ov == "play":
            if c in ("p", "q") or key == 27:
                self.overlay = None
            elif c == "1":
                self.overlay = None
                self._do(P.play(p))
            elif c == "2":
                sw, sh = self.sprite_size()
                self.game = G.CatchGame(self.w - 2, GROUND - sh - TOP, sw, self.rng)
                self.overlay = "catch"
            elif c == "3":
                self.game, self.game_msg = G.PawGame(self.rng), ""
                self.overlay = "paws"
            elif c == "4":
                self.game, self.game_msg = G.MemoryGame(self.rng), ""
                self.mem_x, self.mem_target, self.mem_hop, self.mem_face = self.w / 2 - 3, None, 0, "o.o"
                self.overlay = "memory"
            elif c == "5":
                favorite = min(len(G.SeekGame.SPOTS) - 1, int(p["spot"] * len(G.SeekGame.SPOTS)))
                self.game, self.game_msg = G.SeekGame(favorite, self.rng), ""
                self.reveal = 0
                self.overlay = "seek"
            elif c == "6":
                self.game, self.game_msg = G.MoleGame(self.rng), ""
                self.overlay = "moles"
            elif c == "7":
                self.game, self.game_msg = G.HiLoGame(self.rng), ""
                self.overlay = "hilo"
        elif ov == "memory":
            if c in ("1", "2", "3", "4"):
                spot = int(c) - 1
                ok = self.game.press(spot)
                if ok is not None:
                    self.mem_target = spot
                    self.mem_face = "^.^" if ok else ";.;"
                    x = self._slot_x(spot, 7) + 3
                    for ch, col in (("*", "yellow"), ("+", "green")) if ok else (("x", "red"),):
                        self.add_part(x, GROUND - 4, ch, col, vy=-0.3, ttl=6)
                if ok is False or self.game.done:
                    self._end_memory()
            elif c == "q" or key == 27:
                self._end_memory()
        elif ov == "seek":
            if self.reveal > 0:
                self._finish_seek()
            elif c in ("1", "2", "3", "4"):
                self._seek(int(c) - 1)
            elif c == "q" or key == 27:
                self.overlay, self.game = None, None
        elif ov == "moles":
            if c in ("1", "2", "3", "4"):
                self.game.whack(int(c) - 1)
            elif c == "q" or key == 27:
                self._end_moles()
        elif ov == "hilo":
            if key == curses.KEY_UP or c in ("h", "1"):
                self._hilo("h")
            elif key == curses.KEY_DOWN or c in ("l", "2"):
                self._hilo("l")
            elif c == "q" or key == 27:
                self.overlay, self.game = None, None
        elif ov == "catch":
            if key == curses.KEY_LEFT or c == "a":
                self.game.move(-1)
            elif key == curses.KEY_RIGHT or c == "d":
                self.game.move(1)
            elif c == "q" or key == 27:
                self._end_catch()
        elif ov == "paws":
            if key == curses.KEY_LEFT or c in ("1", "l"):
                self._guess("l")
            elif key == curses.KEY_RIGHT or c in ("2", "r"):
                self._guess("r")
            elif c == "q" or key == 27:
                self.overlay, self.game = None, None

    def _guess(self, side):
        g = self.game
        g.guess(side)
        _, answer, ok = g.last
        side_name = {"l": "left", "r": "right"}[answer]
        self.game_msg = (f"Right! It was in the {side_name} paw." if ok
                         else f"Nope, it was in the {side_name} paw.")
        if g.done:
            self.overlay, self.game = None, None
            self.say(f"{self.game_msg} {P.finish_paws(self.pet, g.wins)}", 100)
            self.react(g.wins >= 2, g.wins == 0)

    def _end_memory(self):
        g = self.game
        self.overlay, self.game = None, None
        if g.rounds == 0 and not g.done:
            self.say("You stopped the game.")
            return
        self.say(P.finish_memory(self.pet, g.rounds), 100)
        self.react(g.rounds >= 3, g.rounds == 0)

    def _seek(self, spot):
        g = self.game
        if spot in g.tried:
            return
        found = g.guess(spot)
        name = self.pet["name"]
        if found:
            self.game_msg = f"Found {name} at {g.SPOTS[spot]}!"
        else:
            self.game_msg = f"Not {g.SPOTS[spot]}..."
        if g.done:                       # stay on the yard for a moment to show where she was
            self.reveal = SEEK_REVEAL
            if not found:
                self.game_msg = f"{name} was hiding at {G.SeekGame.SPOTS[g.hidden]}."

    def _finish_seek(self):
        g = self.game
        self.reveal = 0
        self.overlay, self.game = None, None
        self.say(f"{self.game_msg} {P.finish_seek(self.pet, g.points)}", 100)
        self.react(g.found, not g.found)

    def _end_moles(self):
        g = self.game
        self.overlay, self.game = None, None
        if g.steps < 20:
            self.say("You stopped the game.")
            return
        self.say(P.finish_moles(self.pet, g.score), 100)
        self.react(g.score >= 6, g.score == 0)

    def _hilo(self, side):
        g = self.game
        g.guess(side)
        _, before, new, ok = g.last
        self.game_msg = f"{before} -> {new}: " + ("right!" if ok else "wrong.")
        if g.done:
            self.overlay, self.game = None, None
            self.say(f"{self.game_msg} {P.finish_hilo(self.pet, g.wins)}", 100)
            self.react(g.wins >= 4, g.wins == 0)

    def _end_catch(self):
        g = self.game
        if g.steps < 20:
            msg = "You stopped the game."
        else:
            msg = P.finish_catch(self.pet, g.score)
            self.react(g.score >= 4, g.score == 0)
        self.overlay, self.game = None, None
        self.say(msg, 100)

    # --- per-frame update ---
    def update(self, cols):
        self.tick += 1
        self.w = cols
        if self.tick % 3000 == 0:
            self.season, self.weather = P.conditions()
        self.cloud_x = (self.cloud_x + 0.06) % (cols + 12)
        if self.msg_ttl > 0:
            self.msg_ttl -= 1
        self._next_msg()
        if self.overlay != self.last_overlay:       # opening or closing a menu or game: wipe the screen
            self.last_overlay, self.trans = self.overlay, TRANS_FRAMES
        elif self.trans > 0:
            self.trans -= 1
        splashes = []
        for part in self.parts:
            part[0] += part[6]
            part[1] += part[4]
            part[3] -= 1
            if part[3] <= 0 and part[2] == "'" and part[1] >= GROUND - 1:     # a raindrop hit the ground
                splashes.append(part[0])
        self.parts = [part for part in self.parts if part[3] > 0]
        for x in splashes:
            self.add_part(x, GROUND - 1, ".", "cyan", vy=0, ttl=2)

        if self.overlay == "catch":
            self.game.step()
            self._catch_fx()
            if self.game.done:
                self._end_catch()
            return
        if self.overlay == "memory":
            self.game.step()
            self._memory_step()
            return
        if self.overlay == "moles":
            self.game.step()
            self._mole_fx()
            if self.game.done:
                self._end_moles()
            return
        if self.overlay == "seek":
            if self.reveal > 0:
                self.reveal -= 1
                if self.reveal == 0:
                    self._finish_seek()
            return
        if self.overlay:
            return
        self._weather(cols)
        self._track_stats()

        p = self.pet
        sw, sh = self.sprite_size()
        if p["friend"] and self.fw is None:
            self.fw = Wanderer(cols - 10, self.rng)
        if not p["alive"]:
            P.EFFECTS.clear()
            return
        if P.EFFECTS:                               # several at once (e.g. after a long absence): show the latest
            latest = P.EFFECTS[-1]
            P.EFFECTS.clear()
            self._effect(latest)
        self._world_step()
        part_of_day = P.activity(time.localtime().tm_hour)
        lazy = part_of_day == "drowsy" or p["energy"] < 25 or bool(p["illness"]) or p["health"] < 50
        eager = part_of_day == "active"

        if self.greet and self.tick == 1:           # hop over to say hello
            self.me.mode, self.me.walk_c, self.me.dir = "walk", 0, 1
            self.me.target = max(3, cols // 2 - sw // 2)
        if p["sleeping"]:
            self.me.hop, self.me.squash = 0, False
            self.hide, self.errand = 0, None
            if self.tick % 9 == 0:
                self.spawn(self.rng.choice("zZ"), "cyan", vy=-0.25, ttl=14, spread=1.0, dy=-1)
        elif self.anim:
            self._anim_step()
        elif self.hide > 0:                         # tucked away in the tunnel
            self.hide -= 1
            if self.hide == 0:
                self.start_anim("heart")
        else:
            if not self._errand_step(cols, sw):
                self.me.update(cols, sw, self.rng, lazy, eager, pref=p["spot"] * cols)
                if self.greet and self.me.mode == "idle" and self.tick > 3:
                    self.greet = False
                    self.start_anim("heart")
                    self.say(f"{p['name']} hopped over to greet you!")
                elif not self.errand:
                    self._quirks()
        if not p["sleeping"] and self.hide == 0:
            self._hat_sparkle()
        if self.fw and not p["sleeping"]:
            self.fw.update(cols, 8, self.rng, lazy, eager, pref=self.me.x + self.rng.choice((-8, 8)))
        elif self.fw:
            self.fw.hop, self.fw.squash = 0, False

    def _slot_x(self, i, width):
        """Left edge of the i-th of four evenly spaced things in the yard, each `width` wide."""
        return 2 + i * max(1, (self.w - 4 - width) // 3)

    def _walk(self, who, target, width):
        maxx = max(2, self.w - width - 3)
        who.target = float(min(max(target, 2), maxx))
        who.mode, who.walk_c = "walk", 0
        who.dir = 1 if who.target > who.x else -1

    def _go(self, target, action):
        self.errand = [target, action, False]

    def _errand_step(self, cols, sw):
        """Trot to wherever an event sent her, then do the thing. True on the frame she gets there."""
        if not self.errand:
            return False
        target, action, started = self.errand
        if not started:
            self._walk(self.me, target, sw)
            self.errand[2] = True
        elif self.me.mode == "idle":
            self.errand = None
            if action == "hide":
                self.hide = 50
            else:
                self.start_anim(action)
            return True
        return False

    def _effect(self, name):
        """Act out an event that just happened (see pet.EVENT_EFFECTS)."""
        p, rng = self.pet, self.rng
        if p["sleeping"] or not p["alive"]:
            return
        sw, sh = self.sprite_size()
        if name in ("eat", "wash", "binky"):
            self.start_anim(name)
        elif name == "thunder":
            self.bolt = [rng.randint(3, max(4, self.w - 4)), 8]
            if p["trust"] < 50:
                self.start_anim("tremble")
        elif name == "butterfly":
            from_left = rng.random() < 0.5
            self.butterfly = [-2.0 if from_left else self.w + 2.0, float(rng.randint(TOP + 1, TOP + 3)),
                              1 if from_left else -1, 2 * self.w + 20]
        elif name == "coin":
            for i in range(6):
                self.spawn("$" if i % 2 == 0 else "*", "yellow", vy=-0.3, ttl=9, spread=3, dy=-1)
        elif name == "parcel":
            self.parcel = [rng.randint(3, max(4, self.w - 8)), float(TOP), 90]
            self.start_anim("heart")
        elif name == "lost_toy":
            self.start_anim("sad")
            for _ in range(3):
                self.spawn("?", "yellow", vy=-0.25, ttl=10, spread=2, dy=-1)
        elif name == "found_toy":
            self._go(int(LOST_TOY_AT * self.w) - sw, "heart")
        elif name == "tunnel":
            self._go(int(TUNNEL_AT * self.w) + (9 - sw) // 2, "hide")
        elif name == "hay":
            self._go(int(HAY_AT * self.w) - sw - 1, "eat")
        elif name == "groom" and self.fw:
            self._walk(self.fw, self.me.x + (sw + 2 if self.me.x < self.w / 2 else -10), 8)
            self.start_anim("heart")
            self.add_part(self.fw.x + 3, GROUND - 5, "<3", "red", vy=-0.3, ttl=10)

    def _world_step(self):
        """Lightning, butterflies, parcels and snow."""
        rng = self.rng
        if self.weather == "snowy":
            self.snow = min(2.0, self.snow + 1 / 600)
        else:
            self.snow = max(0.0, self.snow - 1 / 900)     # it melts once the snow stops
        if self.bolt:
            self.bolt[1] -= 1
            if self.bolt[1] <= 0:
                self.bolt = None
        elif self.weather == "rainy" and rng.random() < 0.002:
            self.bolt = [rng.randint(3, max(4, self.w - 4)), 6]
        if self.butterfly:
            b = self.butterfly
            b[0] += b[2] * 0.5
            b[3] -= 1
            if b[3] <= 0 or not -4 <= b[0] <= self.w + 4:
                self.butterfly = None
        if self.parcel:
            pc = self.parcel
            if pc[1] < GROUND - 1:
                pc[1] = min(GROUND - 1.0, pc[1] + 0.5)
            else:
                pc[2] -= 1
                if pc[2] <= 0:
                    for dx in (-1, 0, 1):
                        self.add_part(pc[0] + 1 + dx, GROUND - 2, "*", "yellow", vy=-0.2, ttl=5, vx=dx * 0.3)
                    self.parcel = None

    def _hat_sparkle(self):
        hat = self.pet["hat"]
        if hat == "seasons wreath" and self.tick % 12 == 0:
            self.spawn(",", self.rng.choice(["magenta", "yellow", "green"]), vy=0.25, ttl=8, spread=2, dy=-1)
        elif hat == "treasure circlet" and self.tick % 14 == 0:
            self.spawn("*", "yellow", vy=0, ttl=3, spread=2.5, dy=-1)

    def _track_stats(self):
        """Remember how much each stat just changed, to show a +/- beside its bar."""
        p = self.pet
        for key in list(self.deltas):
            self.deltas[key][1] -= 1
            if self.deltas[key][1] <= 0:
                del self.deltas[key]
        for key in STAT_KEYS:
            change = p[key] - self.prev_stats[key]
            self.prev_stats[key] = p[key]
            if abs(change) >= 3:
                old = self.deltas.get(key)
                self.deltas[key] = [change + (old[0] if old else 0), 24]

    def _catch_fx(self):
        g, (_, sh) = self.game, self.sprite_size()
        for kind, x in g.events:
            col, head = 1 + x, GROUND - sh - 1
            if kind == "good":
                self.add_part(col, head, "+1", "green", vy=-0.35, ttl=8)
                for vx in (-0.4, 0.4):
                    self.add_part(col, head + 1, "*", "yellow", vy=-0.2, ttl=5, vx=vx)
            elif kind == "bad":
                self.add_part(col, head, "-2", "red", vy=-0.35, ttl=8)
                self.add_part(col, head + 1, "x", "red", vy=-0.2, ttl=5)
            else:
                self.add_part(col, GROUND - 1, "~", "yellow", vy=0, ttl=4)
        g.events.clear()

    def _mole_fx(self):
        g = self.game
        for kind, hole in g.events:
            x = self._slot_x(hole, 7)
            if kind == "hit":
                self.add_part(x + 1, GROUND - 4, "BONK!", "yellow", vy=-0.2, ttl=6)
                self.add_part(x + 3, GROUND - 5, "+1", "green", vy=-0.3, ttl=6)
            elif kind == "miss":
                self.add_part(x + 3, GROUND - 3, "-1", "red", vy=-0.3, ttl=6)
            else:
                self.add_part(x + 1, GROUND - 3, "pfft", "cyan", vy=-0.1, ttl=4)
        g.events.clear()

    def _memory_step(self):
        """Ease the rabbit toward the spot that's lit (or the one you just pressed)."""
        g = self.game
        if g.lit is not None:
            self.mem_target, self.mem_face = g.lit, "^.^"
        elif g.phase == "show":
            self.mem_face = "o.o"
        if self.mem_target is not None:
            goal = self._slot_x(self.mem_target, 7) + 3 - self.sprite_size()[0] / 2
            gap = goal - self.mem_x
            self.mem_x = goal if abs(gap) < 0.5 else self.mem_x + gap * 0.35
            self.mem_hop = 1 if abs(gap) > 1.5 else 0

    def _weather(self, cols):
        rng = self.rng
        if self.weather == "rainy":
            for _ in range(2):
                self.add_part(rng.randint(1, cols - 2), TOP, "'", "cyan", vy=1.0, ttl=8)
        elif self.weather == "snowy" and rng.random() < 0.5:
            self.add_part(rng.randint(1, cols - 2), TOP, "*", "white", vy=0.3, ttl=26,
                          vx=rng.uniform(-0.15, 0.15))
        if self.season == "autumn" and rng.random() < 0.12:
            self.add_part(rng.randint(1, cols - 2), TOP, rng.choice(",~"), rng.choice(["yellow", "red"]),
                          vy=0.25, ttl=30, vx=rng.uniform(-0.3, 0.3))

    def _quirks(self):
        """Little habits that show up on their own."""
        p, r = self.pet, self.rng.random()
        if self.cool > 0:
            self.cool -= 1
        if self.me.mode != "idle":
            return
        if (p["happiness"] < 35 or p["hunger"] < 25) and self.cool == 0 and r < 0.01:
            w = P.pronouns(p)
            self.start_anim("thump")
            self.cool = 250
            self.say(f"{p['name']} thumps {w['pos']} foot. {w['Sub']} want{w['s']} some attention!")
        elif p["happiness"] > 85 and p["trust"] >= 25 and r < 0.006:
            self.start_anim("flop")
        elif p["trust"] >= 50 and r < 0.004:
            self.start_anim("heart")
        elif r < 0.012 and not p["illness"]:
            self.start_anim(self.rng.choice(IDLE_ANIMS))

    def _anim_step(self):
        name, t, dur = self.anim
        t += 1
        me = self.me
        me.squash = False
        if name == "binky":
            amp = 4 if self.pet["happiness"] > 85 else 3
            me.hop = round(amp * abs(math.sin(t * math.pi / (dur / 2))))
            me.squash = me.hop == 0
            if t % 3 == 0:
                self.spawn(self.rng.choice("*+"), "yellow", vy=-0.1, ttl=6, spread=5, dy=2)
        elif name == "wash" and t % 2 == 0:
            self.spawn(self.rng.choice("oO"), "cyan", vy=-0.3, ttl=9, spread=4, dy=2)
        elif name == "heart" and t % 3 == 1:
            self.spawn("<3", "red", vy=-0.35, ttl=9, spread=2, dy=-1)
        elif name == "thump":
            me.hop = 1 if t % 2 else 0
            if t % 2 == 0:
                self.spawn("!", "red", vy=-0.2, ttl=4, spread=3, dy=-1)
        elif name == "tremble" and t % 4 == 0:
            self.spawn("'", "cyan", vy=0.2, ttl=4, spread=2, dy=-1)
        elif name == "groom" and t % 6 == 0:
            self.spawn("*", "white", vy=-0.1, ttl=3, spread=2, dy=0)
        elif name == "sad" and t % 8 == 0:
            self.spawn(".", "cyan", vy=0.2, ttl=4, spread=1, dy=0)
        if t >= dur:
            self.anim, me.hop, me.squash = None, 0, False
        else:
            self.anim = (name, t, dur)

    # --- drawing: header, scene, panels ---
    def draw(self, scr):
        scr.erase()
        rows, cols = scr.getmaxyx()
        if cols < MIN_COLS or rows < MIN_ROWS:
            put(scr, 0, 0, f"Window too small: need {MIN_COLS}x{MIN_ROWS}.")
            scr.refresh()
            return
        p = self.pet
        trait = P.TRAITS[p["trait"]][0]
        put(scr, 0, 1, p["name"], self.attr("white", True))
        coins = f"{p['coins']} coins"
        put(scr, 0, cols - len(coins) - 1, coins, self.attr("yellow", True))
        put(scr, 1, 1, f"{P.STAGE_LABEL[p['stage']]}, {P.fmt_hours(P.age_hours(p))} old | {P.status_text(p)} | "
                       f"{trait}, loves {p['favorite']}")
        streak = p["streak"]["count"]
        extra = f" | {streak}-day streak" if streak > 1 else ""
        put(scr, 2, 1, f"{self.season}, {self.weather} | trust: {P.trust_level(p)}{extra}")

        if self.overlay == "catch":
            self._draw_catch(scr, cols)
        elif self.overlay == "memory":
            self._draw_memory(scr, cols)
        elif self.overlay == "moles":
            self._draw_moles(scr, cols)
        elif self.overlay == "seek":
            self._draw_seek(scr, cols)
        elif self.overlay:
            self._draw_overlay(scr, cols)
        else:
            self._sky(scr, cols)
            self._ground(scr, cols)
            self._decor(scr, cols)
            if p["alive"]:
                if self.fw:
                    self._draw_friend(scr)
                self._draw_pet(scr)
            else:
                self._grave(scr, cols)
            self._draw_extras(scr, cols)
            for x, y, ch, _, _, col, _ in self.parts:
                put(scr, int(y), int(x), ch, self.attr(col))
            self._panel(scr, cols)
        if self.trans > 0:                         # wipe: reveal the new screen left to right
            edge = cols * (TRANS_FRAMES - self.trans) // TRANS_FRAMES
            for row in range(TOP, MSG_ROW):
                put(scr, row, edge, " " * (cols - edge))
        if self.msg_ttl > 0:
            put(scr, MSG_ROW, 1, self.msg, self.attr("white", True))
        if not self.overlay:                       # menus and games show their own keys
            put(scr, HELP_ROW, 1, "f:feed p:play c:clean t:cuddle s:sleep r:treat m:medicine")
            put(scr, HELP_ROW + 1, 1, "b:shop w:hat i:about h:history q:quit")
        scr.refresh()

    def _draw_extras(self, scr, cols):
        """Lightning, butterfly, parcel and the lost toy."""
        if self.bolt:
            x, ttl = self.bolt
            for i, row in enumerate(range(TOP, GROUND)):
                put(scr, row, x + (i % 2), "/" if i % 2 == 0 else "\\", self.attr("yellow", True))
            if ttl > 4:                            # flash
                put(scr, TOP, 1, "~" * (cols - 2), self.attr("white", True))
        if self.butterfly:
            bx, by, _, _ = self.butterfly
            put(scr, int(by) + (self.tick // 3) % 2, int(bx), "}{" if self.tick % 4 < 2 else "><",
                self.attr("magenta", True))
        if self.parcel:
            px, py, _ = self.parcel
            put(scr, int(py), px, "[=]", self.attr("yellow", True))
        if self.pet["lost_toy"]:
            put(scr, GROUND - 1, int(cols * LOST_TOY_AT), "?", self.attr("cyan"))

    def _sky(self, scr, cols):
        clear = self.weather == "clear"
        hour = time.localtime().tm_hour + time.localtime().tm_min / 60
        if self.is_night():
            if self.weather not in ("rainy", "snowy"):
                for i, (fx, fy) in enumerate(self.stars):
                    ch = "*" if (self.tick // 7 + i) % 5 == 0 else "."
                    put(scr, TOP + int(fy * 4), 1 + int(fx * (cols - 3)), ch, self.attr("yellow"))
                frac = ((hour - 18) % 24) / 12
                mx = 2 + int(min(1.0, frac) * (cols - 12))
                for i, l in enumerate(MOON_ART):
                    put(scr, TOP + i, mx, l, self.attr("white", True))
        elif clear:
            frac = min(1.0, max(0.0, (hour - 6) / 12))
            sx = 2 + int(frac * (cols - 12))
            sy = round(2 * (2 * abs(frac - 0.5)) ** 2)
            col = "red" if frac < 0.1 or frac > 0.9 else "yellow"
            for i, l in enumerate([" \\|/ ", "-(O)-", " /|\\ "]):
                put(scr, TOP + sy + i, sx, l, self.attr(col, True))
        glow = "yellow" if int(hour) in (6, 7, 18, 19) else "white"
        clouds = [int(self.cloud_x) - 8]
        if not clear:
            clouds.append(int((self.cloud_x * 0.7 + cols // 2) % (cols + 12)) - 8)
        for cx in clouds:
            put(scr, TOP + 1, cx, " .--. ", self.attr(glow))
            put(scr, TOP + 2, cx, "(____)", self.attr(glow))

    def _ground(self, scr, cols):
        color = {"winter": "white", "autumn": "yellow"}.get(self.season, "green")
        bold = self.season in ("spring", "summer")
        row = "".join(self.grass[x % len(self.grass)] for x in range(cols - 2))
        if self.snow >= 1:
            row = "".join("~_.-"[(x * 7 + 3) % 4] for x in range(cols - 2))
        put(scr, GROUND, 1, row, self.attr("white" if self.snow >= 1 else color, bold))
        if self.snow >= 2:
            for frac in (0.06, 0.44, 0.93):
                put(scr, GROUND - 1, int(frac * cols), ".-.", self.attr("white", True))
        flowers = {"spring": ((0.08, "@", "magenta"), (0.22, "@", "yellow"), (0.45, "*", "red"),
                              (0.78, "@", "magenta"), (0.92, "*", "yellow")),
                   "summer": ((0.13, "@", "red"), (0.40, "*", "magenta"), (0.85, "@", "yellow")),
                   }.get(self.season, ())
        if self.snow < 1:
            for frac, ch, col in flowers:
                put(scr, GROUND - 1, int(frac * cols), ch, self.attr(col, True))

    def _decor(self, scr, cols):
        p = self.pet
        if P.has(p, "tunnel"):
            for i, l in enumerate(TUNNEL_ART):
                put(scr, GROUND - 3 + i, int(cols * TUNNEL_AT), l, self.attr("white"))
        if P.has(p, "hay bale"):
            for i, l in enumerate(HAY_ART):
                put(scr, GROUND - 2 + i, int(cols * HAY_AT), l, self.attr("yellow", True))
        if P.has(p, "ball"):
            put(scr, GROUND - 1, int(cols * 0.52), "o", self.attr("red", True))
        if P.has(p, "chew toy"):
            put(scr, GROUND - 1, int(cols * 0.58), "(o)", self.attr("cyan", True))

    def _bunny(self, scr, x, hop, direction, face, stage, ears="normal", color="white",
               hat=None, twitch=False, flop=False, pose=None):
        """Draw one rabbit standing on the ground. Returns (top_row, width)."""
        lines = flopped(face) if flop else sprite(stage, face, twitch, ears, pose)
        if direction < 0:
            lines = mirror(lines)
        sw = max(len(l) for l in lines)
        x = max(1, min(int(x), scr.getmaxyx()[1] - sw - 2))   # wide poses (flop) mustn't clip
        y0 = GROUND - len(lines) - hop
        for i, line in enumerate(lines):
            for j, ch in enumerate(line):
                if ch != " ":
                    put(scr, y0 + i, x + j, ch, self.attr(color, True))
        if hat and not flop:
            art, hat_color = HAT_ART[hat]
            head_col = len(lines[0]) - len(lines[0].lstrip())
            put(scr, y0 - 1, x + head_col + (5 - len(art)) // 2, art, self.attr(hat_color, True))
        return y0, sw

    def _draw_pet(self, scr):
        p, anim, me = self.pet, self.anim, self.me
        if self.hide > 0:                          # inside the tunnel, just peeking out
            tx = int(self.w * TUNNEL_AT)
            put(scr, GROUND - 1, tx + 3, "o.o" if self.tick % 20 > 2 else "-.-", self.attr("white", True))
            return
        name = anim[0] if anim else None
        face = ANIM_FACES.get(name) or FACES[P.mood(p)]
        if name == "eat" and (anim[1] // 2) % 2 == 0:
            face = face[0] + "w" + face[2]
        if name == "wiggle":
            face = face[0] + ("," if anim[1] % 2 else ".") + face[2]
        idle = me.mode == "idle" and not anim and not p["sleeping"]
        twitch = False
        if idle and self.tick % 40 < 3:
            twitch = True
        elif idle and self.tick % 53 < 2:
            twitch = "r"
        pose = None
        if name == "stretch":
            pose = "stretch" if p["stage"] != "kit" else None
        elif me.squash:
            pose = "crouch"
        elif (p["sleeping"] or (idle and p["energy"] < 25)) and p["stage"] != "kit":
            pose = "loaf"
        elif P.mood(p) in ("unhappy", "sick"):
            pose = "droop"
        x = me.x
        if name == "tremble" and anim[1] % 2:
            x += 1
        y0, sw = self._bunny(scr, x, me.hop, me.dir, face, p["stage"], hat=p["hat"],
                             twitch=twitch, flop=name == "flop", pose=pose)
        if name == "eat":
            k = max(1, 3 - anim[1] * 3 // anim[2])      # carrot shrinks as it's eaten
            if me.dir > 0:
                put(scr, y0 + 1, int(me.x) + sw, "==>"[3 - k:], self.attr("yellow", True))
            else:
                put(scr, y0 + 1, int(me.x) - k, "<=="[:k], self.attr("yellow", True))

    def _draw_friend(self, scr):
        p, fw = self.pet, self.fw
        if p["sleeping"]:
            face = "-.-"
        elif self.anim and self.anim[0] in ("heart", "binky"):
            face = "^.^"
        else:
            face = "o.o"
        self._bunny(scr, fw.x, fw.hop, fw.dir, face, "adult", ears="lop", color="magenta",
                    pose="crouch" if fw.squash else None)

    def _grave(self, scr, cols):
        inner = max(5, min(len(self.pet["name"]) + 2, 20))
        name = self.pet["name"][:inner].center(inner)
        stone = [" ." + "-" * inner + ".",
                 " /" + " " * inner + "\\",
                 " |" + "RIP".center(inner) + "|",
                 " |" + name + "|",
                 " |" + " " * inner + "|"]
        gx = cols // 2 - (inner + 4) // 2
        for i, l in enumerate(stone):
            put(scr, GROUND - len(stone) + i, gx, l, self.attr("white"))

    def _panel(self, scr, cols):
        p = self.pet
        if self.show_hist:
            put(scr, STATS_ROW, 1, "Recent history (h to close)", self.attr("white", True))
            entries = p["history"][-5:][::-1]
            if not entries:
                put(scr, STATS_ROW + 1, 1, "Nothing yet.")
            for i, e in enumerate(entries):
                ago = P.fmt_ago(max(0.0, (time.time() - e["t"]) / 3600))
                put(scr, STATS_ROW + 1 + i, 1, f"{ago:>9}  {e['text']}"[: cols - 2])
            return
        barw = min(24, cols - 26)
        for i, (label, key) in enumerate([("Fullness", "hunger"), ("Happiness", "happiness"),
                                          ("Energy", "energy"), ("Cleanliness", "cleanliness"),
                                          ("Health", "health")]):
            v = p[key]
            fill = round(v / 100 * barw)
            color = "green" if v >= 50 else "yellow" if v >= 20 else "red"
            low_blink = v < P.LOW and (self.tick // 4) % 2 == 0
            put(scr, STATS_ROW + i, 1, f"{label:<12}[")
            put(scr, STATS_ROW + i, 14, "#" * fill + "-" * (barw - fill),
                self.attr(color) | (curses.A_REVERSE if low_blink else 0))
            put(scr, STATS_ROW + i, 14 + barw, f"] {v:3.0f}")
            if key in self.deltas:
                d = self.deltas[key][0]
                put(scr, STATS_ROW + i, 14 + barw + 6, f"{d:+.0f}",
                    self.attr("green" if d > 0 else "red", True))

    # --- drawing: full-screen overlays and games ---
    def _draw_ground_strip(self, scr, cols):
        put(scr, GROUND, 1, "".join(self.grass[x % len(self.grass)] for x in range(cols - 2)),
            self.attr("green"))

    def _draw_memory(self, scr, cols):
        g, p = self.game, self.pet
        title, lines = self._memory_lines()
        put(scr, TOP, 1, title, self.attr("white", True))
        put(scr, TOP + 2, 1, lines[2], self.attr("white", True))
        put(scr, TOP + 4, 1, lines[4])
        self._draw_ground_strip(scr, cols)
        for i in range(g.SPOTS):
            lit = g.lit == i
            mat = f"[##{i + 1}##]" if lit else f"[__{i + 1}__]"
            put(scr, GROUND, self._slot_x(i, 7), mat, self.attr("yellow" if lit else "white", lit))
        self._bunny(scr, self.mem_x, self.mem_hop, 1, self.mem_face, p["stage"], hat=p["hat"])
        for x, y, ch, _, _, col, _ in self.parts:
            put(scr, int(y), int(x), ch, self.attr(col))

    def _draw_moles(self, scr, cols):
        g = self.game
        title, lines = self._mole_lines()
        put(scr, TOP, 1, title, self.attr("white", True))
        put(scr, TOP + 2, 1, lines[3])
        self._draw_ground_strip(scr, cols)
        for i in range(g.HOLES):
            x = self._slot_x(i, 7)
            up = i in g.up
            if up:
                put(scr, GROUND - 3, x + 1, ",---,", self.attr("yellow", True))
                put(scr, GROUND - 2, x + 1, "(o.o)", self.attr("yellow", True))
            put(scr, GROUND - 1, x, f"(__{i + 1}__)", self.attr("white", up))
        for x, y, ch, _, _, col, _ in self.parts:
            put(scr, int(y), int(x), ch, self.attr(col))

    def _draw_seek(self, scr, cols):
        g, p = self.game, self.pet
        if self.reveal > 0:
            title = f"Found {p['name']}!" if g.found else f"{p['name']} was here all along..."
        else:
            title = f"Where is {p['name']} hiding?   (guess {len(g.tried) + 1} of {g.GUESSES})"
        put(scr, TOP, 1, title, self.attr("white", True))
        put(scr, TOP + 2, 1, "any key to continue" if self.reveal > 0
            else "1-4: look there    q or Esc: stop")
        if g.tried and self.reveal == 0:
            put(scr, TOP + 3, 1, self.game_msg)
        self._draw_ground_strip(scr, cols)
        for i, (art, color) in enumerate(SEEK_ART):
            x = self._slot_x(i, 9)
            for j, line in enumerate(art):
                put(scr, GROUND - len(art) + j, x, line, self.attr(color, True))
            label = "(empty)" if i in g.tried and i != g.hidden else f"[{i + 1}]"
            put(scr, GROUND + 1, x + (9 - len(label)) // 2, label, self.attr("white"))
        if self.reveal > 0:
            x = self._slot_x(g.hidden, 9)
            hop = 2 if SEEK_REVEAL - self.reveal < 8 else 1
            self._bunny(scr, x + 1, hop, 1, "^.^" if g.found else "o.o", p["stage"], hat=p["hat"])

    def _draw_overlay(self, scr, cols):
        p = self.pet
        title, lines = {"shop": self._shop_lines, "about": lambda: self._about_lines(cols),
                        "play": self._play_lines, "paws": self._paws_lines,
                        "memory": self._memory_lines, "seek": self._seek_lines,
                        "moles": self._mole_lines, "hilo": self._hilo_lines}[self.overlay]()
        put(scr, TOP, 1, title, self.attr("white", True))
        for i, line in enumerate(lines[: MSG_ROW - TOP - 2]):
            put(scr, TOP + 2 + i, 1, line[: cols - 2])
        if self.overlay == "paws":
            face = "^.^" if self.game.last and self.game.last[2] else "o.o"
            self._bunny(scr, cols // 2 - 3, 0, 1, face, p["stage"], hat=p["hat"])
            put(scr, GROUND, 1, "".join(self.grass[x % len(self.grass)] for x in range(cols - 2)),
                self.attr("green"))

    def _shop_lines(self):
        p, lines = self.pet, []
        for i, name in enumerate(P.SHOP_ORDER):
            kind, price, desc = P.ITEMS[name]
            n = p["inventory"].get(name, 0)
            status = ("owned" if n and kind != "consumable" else f"x{n}" if n else "")
            key = "0" if i == 9 else str(i + 1)
            lines.append(f"{key}  {name:<13}{price:>3}c  {status:<6} {desc}")
        lines += ["", "Press a number to buy. b, q or Esc to close.", self.shop_msg]
        return f"Shop - you have {p['coins']} coins", lines

    def _play_lines(self):
        name = self.pet["name"]
        return f"How should {name} play?", [
            "1  Free play      hop around and do a binky",
            "2  Carrot catch   catch carrots, dodge the rotten ones",
            "3  Which paw?     guess where the treat is hiding",
            "4  Memory hops    repeat the pattern of hops",
            "5  Hide and seek  find where she's hiding",
            "6  Mole bonk      bonk the moles as they pop up",
            "7  Higher/lower   guess the next number",
            "", "p, q or Esc to cancel"]

    def _memory_lines(self):
        g = self.game
        boxes = []
        for i in range(g.SPOTS):
            boxes.append("[ # ]" if g.lit == i else f"[ {i + 1} ]")
        prompt = ("Watch..." if g.phase == "show"
                  else f"Your turn! ({g.pos + 1} of {len(g.sequence)})")
        return f"Memory hops   (patterns repeated: {g.rounds})", [
            "   ".join(boxes), "", prompt, "", "1-4: repeat the hops    q or Esc: stop"]

    def _seek_lines(self):
        g, name = self.game, self.pet["name"]
        spots = [f"{i + 1}  {s}" + ("  (empty)" if i in g.tried else "")
                 for i, s in enumerate(g.SPOTS)]
        return f"Where is {name} hiding?   (guess {len(g.tried) + 1} of {g.GUESSES})", spots + [
            "", self.game_msg, "", "1-4: look there    q or Esc: stop"]

    def _mole_lines(self):
        g = self.game
        holes = ["(^.^)" if i in g.up else "(___)" for i in range(g.HOLES)]
        keys = [f"  {i + 1}  " for i in range(g.HOLES)]
        return f"Score {g.score}   Time {g.seconds_left}s", [
            "  ".join(holes), "  ".join(keys), "", "1-4: bonk the mole    q or Esc: stop"]

    def _hilo_lines(self):
        g = self.game
        return f"Higher or lower?   (round {min(g.round + 1, g.ROUNDS)} of {g.ROUNDS})", [
            f"The number is {g.current} (1-10). Will the next one be...", "",
            "1, h or up arrow:    higher (a tie counts)",
            "2, l or down arrow:  lower (a tie counts)",
            "q or Esc:            stop playing",
            "", self.game_msg, f"Correct so far: {g.wins}"]

    def _paws_lines(self):
        g = self.game
        return f"Which paw is hiding the treat?   (round {min(g.round + 1, g.ROUNDS)} of {g.ROUNDS})", [
            "1 or left arrow:  left paw",
            "2 or right arrow: right paw",
            "q or Esc:         stop playing",
            "", self.game_msg if g.last else "", f"Correct so far: {g.wins}"]

    def _about_lines(self, cols):
        p = self.pet
        w = P.pronouns(p)
        label, desc, _ = P.TRAITS[p["trait"]]
        spot = ("on the left side of the yard" if p["spot"] < 0.35 else
                "on the right side of the yard" if p["spot"] > 0.65 else "in the middle of the yard")
        wait = {"dawn": "early mornings", "dusk": "evenings"}[p["chrono"]]
        toy = p["favorite_toy"] + (" (owned)" if P.has(p, p["favorite_toy"]) else "")
        friend = (f"{p['friend']['name']} has been around for "
                  f"{P.fmt_hours_long(max(0.0, (time.time() - p['friend']['arrived']) / 3600))}."
                  if p["friend"] else
                  f"No friend yet. Wild rabbits visit once {w['sub']} trust{w['s']} you.")
        owned = [f"{n} x{c}" if P.ITEMS.get(n, ("hat",))[0] == "consumable" else n
                 for n, c in p["inventory"].items() if c > 0]
        found = [f"{n} x{c}" if c > 1 else n for n, c in p["collection"].items()]
        meals = [f"{n} x{c}" if c > 1 else n for n, c in Counter(p["meals"]).most_common()]
        gc = p["game_coins"]
        earned = gc["earned"] if gc["day"] == time.strftime("%Y-%m-%d") else 0
        nothing_found = f"nothing yet ({w['sub']} leave{w['s']} gifts when you are away)"
        paras = [
            f"{p['name']} is {P.STAGE_PHRASE[p['stage']]}, {P.fmt_hours_long(P.age_hours(p))} old.",
            f"Personality: {label} ({desc}). Loves {p['favorite']}. Favorite toy: {toy}.",
            f"Recent meals: {', '.join(meals) or 'nothing yet'}.",
            f"{w['Sub']} like{w['s']} to rest {spot} and {w['is']} liveliest in the {wait}.",
            f"Trust: {P.trust_level(p)} ({p['trust']:.0f}/100). Visit streak: {p['streak']['count']} "
            f"day{'s' if p['streak']['count'] != 1 else ''}.",
            f"Friend: {friend}",
            f"Wearing: {p['hat'] or 'nothing'}.  You own: {', '.join(owned) or 'nothing yet'}.",
            f"Found so far: {', '.join(found) or nothing_found}.",
            f"Mini-game coins today: {earned}/{P.GAME_COIN_CAP}.",
            "Sets: " + ", ".join(
                f"{label} {sum(1 for t in things if p['collection'].get(t))}/{len(things)}"
                + (" (done)" if key in p["sets_done"] else "")
                for key, (label, things, _, _) in P.COLLECTION_SETS.items()) + ".",
        ]
        lines = []
        for para in paras:
            lines += textwrap.wrap(para, max(20, cols - 4)) or [""]
        return "About your rabbit (press any key to close)", lines

    def _draw_catch(self, scr, cols):
        g, p = self.game, self.pet
        put(scr, TOP, 1, f"Score {g.score}   Time {g.seconds_left}s   (a/d or arrows, q or Esc quits)",
            self.attr("white", True))
        self._ground(scr, cols)
        for x, y, kind in g.items:
            put(scr, TOP + 1 + int(y), 1 + x, "v" if kind == "c" else "x",
                self.attr("yellow" if kind == "c" else "red", True))
        self._bunny(scr, 1 + g.px, 0, 1, "^.^", p["stage"], hat=p["hat"])
        for x, y, ch, _, _, col, _ in self.parts:
            put(scr, int(y), int(x), ch, self.attr(col))


# ---------- main loop ----------

def _state_key(pet):
    """Snapshot of everything except the clock, to tell whether a key changed anything."""
    return json.dumps({k: v for k, v in pet.items() if k != "last_seen"}, sort_keys=True)


def _away(pet, now, last_key):
    """True if this catch-up should count as an absence: no dying, gentler decay."""
    return now - pet["last_seen"] > AWAY_GAP_S or now - last_key > IDLE_AWAY_S


def run(stdscr, pet):
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    stdscr.keypad(True)
    stdscr.timeout(int(FRAME_S * 1000))
    scene = Scene(pet, init_colors())
    last_clock = last_frame = last_save = last_key = time.time()
    try:
        while True:
            key = stdscr.getch()
            now = time.time()
            if key not in (-1, curses.KEY_RESIZE):
                notes = P.catch_up(pet, now, away=_away(pet, now, last_key))[1]
                last_key = now
                for note in notes:
                    scene.note(note)
                before = _state_key(pet)
                if scene.handle_key(key):
                    break                                # the finally block saves
                if notes or _state_key(pet) != before:
                    P.save_state(pet)
                    last_save = now
            if now - last_clock >= 1.0:                  # live time passing
                last_clock = now
                away = _away(pet, now, last_key)
                notes = P.catch_up(pet, now, away=away)[1] + P.check_in(pet, now)
                for note in notes:
                    scene.note(note)
                if notes:
                    P.save_state(pet)
                    last_save = now
            if now - last_frame >= FRAME_S * 0.9:
                last_frame = now
                scene.update(stdscr.getmaxyx()[1])
                scene.draw(stdscr)
            if now - last_save > 30:
                last_save = now
                P.save_state(pet)
    finally:
        P.catch_up(pet)
        P.save_state(pet)


PRONOUN_ALIASES = {"her": "she", "him": "he", "them": "they"}


def create_pet():
    choice = input("Is your new rabbit a she, he or they? [she] ").strip().lower()
    choice = PRONOUN_ALIASES.get(choice, choice)
    pronouns = choice if choice in P.PRONOUNS else "she"
    w = P.pronouns({"pronouns": pronouns})
    name = input(f"You have a new rabbit! What will you name {w['obj']}? ").strip() or "Bun"
    pet = P.new_pet(name, pronouns=pronouns)
    label, desc, _ = P.TRAITS[pet["trait"]]
    print(f"Meet {name}! {w['Sub']} {w['is']} {label} ({desc}) and love{w['s']} {pet['favorite']}.")
    print(f"{w['Sub']} start{w['s']} with 10 coins. Press b in the game to visit the shop.")
    for note in P.check_in(pet):
        print(f"  - {note}")
    input("Press Enter to go to the hutch...")
    return pet


def away_report(pet, hours, notes):
    if hours < 0.02 and not notes:
        return
    if hours >= 0.02:
        away = P.fmt_hours_long(hours)
        away = away if away.startswith("less") else f"about {away}"
        print(f"\nWelcome back! You were away for {away}.")
    if notes:
        print("Since you last visited:")
        for n in notes:
            print(f"  - {n}")
    input("\nPress Enter to continue...")


def _main():
    pet = P.load_state()
    if pet is None:
        pet = create_pet()
    else:
        hours, notes = P.catch_up(pet, away=True)
        away_report(pet, hours, notes + P.check_in(pet))
    P.save_state(pet)

    while True:
        curses.wrapper(run, pet)
        if pet["alive"]:
            print(f"Bye! {pet['name']} will be here when you get back.")
            break
        if input("Adopt a new rabbit? [y/N] ").strip().lower().startswith("y"):
            pet = create_pet()
            P.save_state(pet)
        else:
            break


def main():
    locale.setlocale(locale.LC_ALL, "")
    os.environ.setdefault("ESCDELAY", "25")   # curses waits 1s after Esc by default
    try:
        _main()
    except (KeyboardInterrupt, EOFError):
        # run() saves in its finally block, so a Ctrl-C mid-game loses nothing.
        print("\nBye!")


if __name__ == "__main__":
    main()
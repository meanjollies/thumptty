# Thumptty

A virtual pet rabbit that lives in your terminal. Feed, play, cuddle,
and watch your rabbit grow up! Time keeps passing while you're away,
so there may be stories (and gifts) waiting when you come back.

[![Run Python Tests](https://github.com/meanjollies/thumptty/actions/workflows/tests.yml/badge.svg)](https://github.com/meanjollies/thumptty/actions/workflows/tests.yml)

```
 (\_/)
 (^.^)
c(")(")
""',.'"",.''"'.,""'"
```

No dependencies outside the standard library.

## Requirements

- Python 3.11 or newer
- A terminal at least **58 columns × 22 rows**
- **Windows only:** curses isn't built in, so install it first:
  ```
  pip install windows-curses
  ```

## Getting started

```
git clone https://github.com/meanjollies/thumptty.git
cd thumptty
python3 thumptty.py
```

The first time you run it, you choose your rabbit's pronouns (she, he or they)
and a name. Each rabbit gets a random personality, favorite food, favorite toy
and favorite time of day.

## Controls

### In the hutch

| Key | Action |
|-----|--------|
| `f` | Feed |
| `p` | Play (opens the play menu) |
| `c` | Clean the hutch |
| `t` | Cuddle |
| `s` | Put to sleep / wake up |
| `r` | Give a treat |
| `m` | Give medicine (or visit the vet) |
| `b` | Open the shop |
| `w` | Change hats |
| `i` | About your rabbit: personality, collection, friends, meals |
| `h` | Show or hide recent history |
| `q` | Quit |

### Menus and mini-games

| Where | Keys |
|-------|------|
| Shop | `1`–`9`, `0` to buy; `b`, `q` or `Esc` to close |
| Play menu | `1` free play, `2` carrot catch, `3` which paw, `4` memory hops, `5` hide and seek, `6` mole bonk, `7` higher or lower; `p`, `q` or `Esc` to cancel |
| Carrot catch | `a`/`d` or arrow keys to move; `q` or `Esc` to stop |
| Which paw? | `1`, `l` or left arrow; `2`, `r` or right arrow; `q` or `Esc` to stop |
| About screen | any key to close |

### Graphics and animation

- **Poses:** she crouches before and after a hop, flattens her ears, loafs when
  tired or asleep, droops her ears when sad or ill, and stretches or wiggles her
  nose now and then. Older rabbits do the full-length stretch and loaf.
- **Events are acted out:** she trots to her tunnel and hides, runs to the hay,
  runs to a toy she found, trembles in thunder (with a lightning flash), watches
  butterflies, and gets parcels dropped in the yard. A lost toy is shown lying
  in the yard.
- **Sky and weather:** the sun and moon cross the sky with the time of day,
  raindrops splash, snow piles up, and the seasons wreath and treasure circlet
  sparkle.
- **Games:** memory hops, moles and hide and seek are drawn in the yard. Hide and
  seek reveals where she was before paying out.
- **Menus** wipe in, stats show a `+`/`-` when they change, and bars that are
  nearly empty blink.

## How it works

### Stats
Your rabbit has five stats, shown as bars: **Fullness, Happiness, Energy,
Cleanliness** and **Health**. The first four go down over time. If they stay very
low, health starts to drop. Higher is always better.

### Time passes while you're away
The game doesn't run in the background. Instead, when you open it, it works out
everything that happened since your last visit and shows a "while you were away"
report.

- **Your rabbit can't die while you're away.** An absence can lower health to 10
  at most. Death from neglect can only happen while the app is open and being played.
- **Long absences are gentler.** After 12 hours away, stats drop at half speed.
- **Leaving the app open counts as away.** If your computer sleeps, or nobody
  presses a key for 30 minutes, the same protections apply.
- Absences of more than 48 hours count as 48 hours.

### Growing up
Every rabbit starts as a baby, becomes a young rabbit after 1 day and an adult
after 3 days. Every week brings a birthday and 10 bonus coins.

### Personality
Each rabbit has one trait that changes how fast its stats drop:

| Trait | Effect |
|-------|--------|
| Greedy | always hungry |
| Bouncy | burns through energy |
| Tidy | rarely needs a clean-up |
| Clingy | gets lonely fast (but loves cuddles more) |

Each rabbit also has a **favorite food** (feeding it gives a bonus), a
**favorite toy**, a **favorite spot** in the yard and a **favorite time of day**
(dawn or dusk). Visiting during that time gives a happiness bonus once a day.

### Trust
Good care builds trust, but slowly: repeating the same kind of care within an
hour earns less and less, and a rabbit that's already happy, or a hutch that's
already clean, earns nothing. Neglect and untreated illness erode it. Trust goes from
*wary* to *curious*, *friendly* and *devoted*. Higher trust unlocks:
- a hop over to greet you when you arrive
- rarer gifts while you're away
- a wild **friend rabbit** who may move into the yard once your rabbit is an adult

### Coins
You start with 10 coins. Earn more from:
- daily visits (streaks pay more, up to 7 coins a day)
- gifts left for you while you're away
- birthdays
- mini-games (at most 20 coins a day)

### The shop

| Item | Price | What it does |
|------|-------|--------------|
| Bow, party hat, flower crown, top hat | 10–30 | Hats to wear (`w` to change) |
| Ball | 15 | Playtime is less tiring |
| Chew toy | 12 | Playtime is extra fun |
| Tunnel, hay bale | 20–25 | Yard decor that slows down loneliness |
| Treat | 3 | A happiness boost (not when full); too many in 6 hours can cause a tummy ache, or make a sick rabbit worse |
| Medicine | 10 | Cures illness |

### Illness
Random events can cause a tummy ache or the sniffles, and so can too many treats.
A sick rabbit slowly loses health. You can:
- give medicine (10 coins in the shop)
- visit the vet (25 coins; free if health is below 40 and you can't pay)
- wait: an illness clears up on its own after 24 hours

### Mini-games
- **Carrot catch:** 15 seconds of catching falling carrots (+1 point) and
  dodging rotten ones (−2 points).
- **Which paw?** Three rounds of guessing which paw is hiding a treat.
- **Memory hops:** she hops between four spots; repeat the pattern with `1`–`4`.
  Each round adds a hop, and one mistake ends the game (up to 6 rounds).
- **Hide and seek:** she's hiding in one of four yard spots (`1`–`4`). You get
  three guesses; finding her sooner pays more. She hides at her favorite spot most often.
- **Mole bonk:** moles pop up at four holes; press `1`–`4` to bonk them before they duck
  away. A wrong key costs a point.
- **Higher or lower:** five rounds of guessing whether the next number (1–10) is
  higher (`1`, `h` or up) or lower (`2`, `l` or down). A tie counts as right.

All mini-games share the 20-coins-a-day limit.

### Random events and gifts
Things happen on their own while the app is open or you're away:
- **Personality:** greedy rabbits raid the pantry, bouncy ones binky, tidy ones groom
  themselves, and clingy ones wait by the door.
- **Weather and time:** rain, thunderstorms (a wary rabbit is scared; a devoted one
  cuddles up to you), snow, autumn leaves, spring and summer flowers, and stargazing at night.
- **Your things:** a tunnel, hay bale or hat gets used. A toy can get lost in the
  yard, and she'll find it again before long (it doesn't help playtime until then).
- **Rare finds:** a buried coin, a butterfly, or a mysterious parcel.

Gifts left while you're away include seasonal finds (pressed flower, seashell,
pinecone, snowflake charm) and high-trust rarities (acorn crown, moonstone).
Complete a **collection set** (see `i`) for coins and a hat the shop doesn't sell:
- *Seasons:* all four seasonal finds, for the seasons wreath
- *Treasures:* shiny button, bottle cap, feather and four-leaf clover, for the treasure circlet

### The world
Seasons and weather follow your computer's clock: flowers in spring and summer,
falling leaves in autumn, snow in winter, and stars at night. Seasons assume the
northern hemisphere.

## Save file

Your rabbit is saved to `~/.thumptty.json`. Saving happens automatically, and a
crash mid-save can't corrupt the file.

To use a different file (for example, to test without touching your real rabbit),
set `THUMPTTY_STATE`:
```
THUMPTTY_STATE=/tmp/test_thumptty.json python3 thumptty.py
```

To start over, delete the save file.

## Project layout

| File | What's in it |
|------|--------------|
| `thumptty.py` | The screen: animation, menus, main loop (curses) |
| `pet.py` | All game logic: stats, time, events, shop, illness, trust (no screen code) |
| `games.py` | The mini-games as plain logic |
| `test_pet.py` | Unit tests |

## Testing

```
python3 -m unittest -q test_pet
```

All 108 tests should pass. They never wait for real time: a "two-day absence"
is just a timestamp. If curses isn't installed, the screen tests are
skipped and the result shows `OK (skipped=N)`.

## License

MIT

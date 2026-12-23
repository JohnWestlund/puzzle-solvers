# Handoff

Nothing was published or deployed, no pull request was opened, and the licence
is unchanged.

## Branches

| branch | from | holds |
|---|---|---|
| `push/sat-backend` | `claude/generalize-solvers` | steps 1-5, ending at `24b4d71` |
| `push/web-frontend` | `push/sat-backend` | part 2 (steps 7-12), sound and movement, and this file |

## Done

| step | what | evidence |
|---|---|---|
| 1 | SAT backend for Numberlink behind the same interface; python-sat optional, search stays the default without it | `13c6ce6`, `ead8809` |
| 2 | Backends cross-checked | `python tools/crosscheck.py --count 6000 --seed 1` at `24b4d71`: 6,000 puzzles up to 8x8 (3,899 unsolvable, 1,666 unique, 435 several), **0 mismatches** |
| 3 | Unique 10x10, 12x12, 14x14 from a seed; median/worst 0.01/0.06 s, 0.05/0.28 s, 0.56/2.84 s over seeds 0-49 | `d272977`; `tools/bench_generate.py`; README "Large grids" |
| 4 | `pack` and `check-pack`: easy to hard, rating, solution, proof of uniqueness, same seed same bytes | `9354023`, `4cf5542`, `0df7318`; `tests/test_pack.py` |
| 5 | The old score does **not** order large puzzles well; a score averaged over 8 orientations is what packs use | [docs/RATING.md](docs/RATING.md); `tools/rating_study.py`; `dbab5a0`, `24b4d71` |
| 7-12 | The web page | [docs/WEB.md](docs/WEB.md), each item ticked with its evidence; screenshots in [docs/screenshots/](docs/screenshots) |

**Sound and movement** (added afterwards, `c199b45`, `52f69cd` and `f1a1804`): paths and
pieces snap and click, answers arrive one connection at a time, a puzzle with no
answer shakes, setting up ticks, and Solve lights up when the puzzle is ready.
What each does, and its test, is in [docs/WEB.md](docs/WEB.md#sound-and-movement).
A review of the first commit found ten defects; the second fixes them, with
tests. Those fixes were not reviewed a second time.

To run it on a Mac, from a clone of this repository:

```
git fetch origin push/web-frontend
git switch push/web-frontend
git pull --ff-only
python3 tools/build_web.py
python3 -m http.server -d dist/web --bind 127.0.0.1 8000
```

then open <http://localhost:8000/>. Ctrl-C stops the server.

Tests on the final code: **184 Python tests and 201 browser tests passed**,
4 browser tests skipped by design, in Chromium, Firefox, WebKit and two phone
profiles. The baseline and each step's counts are in the commit history.

Headline numbers for the page: 4.84 MB first download, ready in 2.4 s locally
and 10.2 s at 5 Mbit/s; Numberlink puzzles with an answer solve in seconds up
to 18x18.

Each piece was checked by a fresh reviewer. The last review of the page before the effects proved
13 defects, among them that an update could leave visitors on the old files and
that a pasted link could crash the drawing. They were fixed, with regression
tests for the serious ones; the fixes were not reviewed a second time.

## Not done

- **Step 6** (a new puzzle type): left out, as the task says to do rather than
  run short on the page.
- **Not checked:** a real phone, a Mac, real Safari, a real screen reader, a
  real web host. Nobody has heard the sounds or watched the movement: the tests
  count what the page starts. The python-sat build of the page was only tried briefly in Chromium.
  Difficulty scores have never been compared with how long people take.
- **Known, not fixed:**
  - `tiling --generate` prints a piece that starts with a wall without its
    backslash, so that line fails when pasted back into the command line. It
    did so before this work. The page reads it and writes it correctly.
  - The page merges identical pieces into one with a count, so the piece
    letters in its solution can differ from the command line's when a paste
    listed them apart. The placements are the same.
  - The search backend can take minutes on some unsolvable 8x8 puzzles without
    the fill rule.
  - If the same website already has a service worker on a parent path, "works
    offline" might show a moment early (from reading the code; not reproduced).

## Decided

The page stays with the built-in solver (2026-12-23); see
[BLOCKING_QUESTIONS_PUSH.md](BLOCKING_QUESTIONS_PUSH.md).

## Open questions, with recommended answers

1. **Do the sounds and timings feel right?** Recommended: try them on the Mac
   and a phone before changing anything. Pitch, loudness and length are in
   `web/juice.js`.
2. **Which puzzle type next?** Recommended: Star Battle. The input is tiny, the
   counting over rows, columns and regions gives a player's code real
   deductions to find, and it should fit the exact cover engine's column
   capacities. I have not designed it; whether the no-touching rule fits the
   engine is the first thing to check.
3. **Is the difficulty score good enough for levels?** Recommended: use it to
   order packs now, and record how long testers take on one pack before
   relying on it.

## Prompt for the next session

```
Project: puzzle-solvers. This repository is public. Base push/web-frontend.
Work on push/next. Read HANDOFF_PUSH.md, DECISIONS_PUSH.md and docs/WEB.md
first, and run the tests to record the baseline.

1. Give the built-in solver a proof for a common hopeless case: two pairs whose
   four ends lie on the rim of the grid and alternate around it can never be
   joined. Say so in words on the page and cross-check it against the search.
2. Fix the missing backslash in `tiling --generate` output, with a test that
   pastes the printed line back into the command line.
3. Add Star Battle on the exact cover engine: solve, count, check, generate
   unique puzzles from a seed, and add it to level packs.

The page stays with the built-in solver; don't change that.
Keep the licence as it is. Mention no other project of mine. Don't publish or
deploy. End by pushing an updated HANDOFF_PUSH.md and a summary of five lines.
```

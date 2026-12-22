# Handoff

Nothing was published or deployed, no pull request was opened, and the licence
is unchanged.

## Branches

| branch | from | holds |
|---|---|---|
| `push/sat-backend` | `claude/generalize-solvers` | steps 1-5, ending at `24b4d71` |
| `push/web-frontend` | `push/sat-backend` | part 2 (steps 7-12) and this file |

## Done

| step | what | evidence |
|---|---|---|
| 1 | SAT backend for Numberlink behind the same interface; python-sat optional, search stays the default without it | `13c6ce6`, `ead8809` |
| 2 | Backends cross-checked | `python tools/crosscheck.py --count 6000 --seed 1` at `24b4d71`: 6,000 puzzles up to 8x8 (3,899 unsolvable, 1,666 unique, 435 several), **0 mismatches** |
| 3 | Unique 10x10, 12x12, 14x14 from a seed; median/worst 0.01/0.06 s, 0.05/0.28 s, 0.56/2.84 s over seeds 0-49 | `d272977`; `tools/bench_generate.py`; README "Large grids" |
| 4 | `pack` and `check-pack`: easy to hard, rating, solution, proof of uniqueness, same seed same bytes | `9354023`, `4cf5542`, `0df7318`; `tests/test_pack.py` |
| 5 | The old score does **not** order large puzzles well; a score averaged over 8 orientations is what packs use | [docs/RATING.md](docs/RATING.md); `tools/rating_study.py`; `dbab5a0`, `24b4d71` |
| 7-12 | The web page | [docs/WEB.md](docs/WEB.md), each item ticked with its evidence; screenshots in [docs/screenshots/](docs/screenshots) |

Tests on the final code: **184 Python tests and 101 browser tests passed**,
4 browser tests skipped by design, in Chromium, Firefox, WebKit and two phone
profiles. The baseline and each step's counts are in the commit history.

Headline numbers for the page: 4.83 MB first download, ready in 2.4 s locally
and 10.2 s at 5 Mbit/s; Numberlink puzzles with an answer solve in seconds up
to 18x18.

Each piece was checked by a fresh reviewer. The last review of the page proved
13 defects, among them that an update could leave visitors on the old files and
that a pasted link could crash the drawing. They were fixed, with regression
tests for the serious ones; the fixes were not reviewed a second time.

## Not done

- **Step 6** (a new puzzle type): left out, as the task says to do rather than
  run short on the page.
- **Not checked:** a real phone, real Safari, a real screen reader, a real web
  host. The python-sat build of the page was only tried briefly in Chromium.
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

## Open questions, with recommended answers

1. **Which solver should the published page use?** See
   [BLOCKING_QUESTIONS_PUSH.md](BLOCKING_QUESTIONS_PUSH.md). Recommended: let a
   session build python-sat for Pyodide without Lingeling (a new build
   dependency, so it needs your yes). Until then the built-in solver is in
   place and publishable.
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

1. [Only if you approve Emscripten as a build dependency] Build python-sat for
   Pyodide without Lingeling, pinned and checksummed, make it the page's
   solver, and include its licence texts. Re-run the browser tests and the
   size and time measurements, and update docs/WEB.md.
2. Give the built-in solver a proof for a common hopeless case: two pairs whose
   four ends lie on the rim of the grid and alternate around it can never be
   joined. Say so in words on the page and cross-check it against the search.
3. Fix the missing backslash in `tiling --generate` output, with a test that
   pastes the printed line back into the command line.
4. Add Star Battle on the exact cover engine: solve, count, check, generate
   unique puzzles from a seed, and add it to level packs.

Keep the licence as it is. Mention no other project of mine. Don't publish or
deploy. End by pushing an updated HANDOFF_PUSH.md and a summary of five lines.
```

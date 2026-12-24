# Handoff

Nothing was published or deployed, no pull request was opened, nothing went
into `main`, and the licence is unchanged.

## Branches

| branch | from | holds |
|---|---|---|
| `push/sat-backend` | `claude/generalize-solvers` | steps 1-5 as first delivered, ending at `24b4d71` |
| `push/web-frontend` | `push/sat-backend` | **everything**: the above, part 2, step 6, later fixes, and this file. Use this one |
| `claude/zealous-edison-0mep5g` | `push/web-frontend` | where the edge check was built; merged back into `push/web-frontend` |

## Done

| step | what | evidence |
|---|---|---|
| 1 | SAT backend for Numberlink behind the same interface; python-sat optional, search stays the default without it | `13c6ce6`, `ead8809` |
| 2 | Backends cross-checked | `python tools/crosscheck.py --count 6000 --seed 1`, rerun with the edge check: 6,000 puzzles up to 8x8 (3,899 unsolvable, 1,666 unique, 435 several), **0 mismatches** |
| 3 | Unique 10x10, 12x12, 14x14 from a seed; median/worst 0.01/0.06 s, 0.05/0.28 s, 0.56/2.84 s over seeds 0-49 with python-sat; without it 14x14 is 20 s median, 92 s worst | README "Large grids" |
| 4 | `pack` and `check-pack`: easy to hard, rating, solution, proof of uniqueness, same seed same bytes | `tests/test_pack.py` |
| 5 | The old score does **not** order large puzzles well; a score averaged over 8 orientations is what packs use | [docs/RATING.md](docs/RATING.md) |
| 6 | Star Battle: solve, count, check, rate, generate, level packs, and on the page | README "Star Battle" |
| 7-12 | The web page | [docs/WEB.md](docs/WEB.md); [docs/screenshots/](docs/screenshots) |

Added in the last round (2026-12-23 and 24):

- **Puzzles that cannot work are answered at once**, with the reason: two pairs
  whose ends take turns around the edge (both solvers ran past 30 s on two such
  pairs on an empty 10x10), and a pair that walls separate.
- **Offline copy and releases** (`web/sw.js`): a half-finished upload is not
  stored; a host that adds to pages changes nothing; a newer release's files are
  not deleted by the one before; lost files are fetched again; old pages are
  never shown over new scripts. `tools/check_release.py` checks an upload.
- **Without python-sat**, packs and `numberlink --generate` no longer stall on
  large grids.
- **Timed on a slowed processor** ([docs/WEB.md](docs/WEB.md)).

**Tests** (2026-12-24, the final code): 252 Python tests passed. The whole
browser suite, in Chromium, Firefox, WebKit and two phone profiles: **346
passed, 6 skipped by design, 1 failed**. The failure was a race in the test
itself, which looked before a shared link had been drawn: fixed in `1ac8aaf`
(a test-only change), then 20 of 20 passed, and with the page's link handling
slowed on purpose the old test fails and the new one passes. Page figures: 4.86
MB first download, ready in 1.9 s locally and 10.2 s at 5 Mbit/s.

To run the page on a Mac, from a clone of this repository:

```
git fetch origin push/web-frontend
git switch push/web-frontend
git pull --ff-only
python3 tools/build_web.py
python3 -m http.server -d dist/web --bind 127.0.0.1 8000
```

then open <http://localhost:8000/>. Ctrl-C stops the server.

## Reviews

Fresh reviewers were asked to prove the work wrong. In the last round:

| what was reviewed | the worst it found |
|---|---|
| fixes not reviewed before | the offline copy could be stored half old and half new, for good |
| the edge check and that fix | no solvable puzzle rejected (1.2 million tried); but a host adding to a page stranded returning visitors |
| the fix for that | a half-written page could be stored; one release deleted the next one's files |
| pages moved inside the worker | with the stored files lost, old pages ran new scripts; the upload check passed a broken `sw.js` |
| the worker as a whole | release logic held; a browser storage error could take the site down, and "works offline" could be claimed with nothing stored |

All of those are fixed. The last two small fixes (`7aa5506`) were not reviewed
again.

## Not done

- **Not checked:** a real phone, a Mac, real Safari, a real screen reader, a
  real web host. Nobody has heard the sounds or watched the movement: the tests
  count what the page starts. Whether the piece set-up is clear to a person has
  not been tried on one. Difficulty scores have never been compared with how
  long people take. The python-sat build of the page was only tried briefly.
  The slow-processor figures are Chromium with a quarter of one core, not a
  phone.
- **Known, not fixed:**
  - A puzzle with no answer that neither check sees can take many minutes,
    including crossing pairs one square in from the edge or along walls.
  - A drawing grid grows left or up only after **Done** and **Edit shape**.
  - Piece letters can skip (a, b, c, f) after pieces are removed or merged, and
    can differ from the command line's when a paste listed identical pieces
    apart. The placements are the same.
  - **Copy text** copies the arguments, not the full command.
  - `check-pack` on a hostile file can use close to 1 GB of memory.
  - Without python-sat, `numberlink -g`, `solve()`, `count()` and `rate()` use
    the plain search on large grids, which can take minutes. Pass
    `--backend builtin` or `backend="builtin"` (`rate()` has no such choice).
  - In WebKit a new release can take over while the old page is still loading,
    so one visit might mix old and new files; a reload puts it right. Seen only
    as the early takeover, never as a broken page.
  - A host that minifies scripts or styles keeps returning visitors on the
    release they have. `tools/check_release.py` does not ask for Brotli copies.
  - `test_ctrl_c_during_sat_is_a_keyboard_interrupt` failed once, on a busy
    machine, and passed alone and in the runs after.
- **Another branch, not from this work:** `push/leftovers-2026-12-23`
  (`whiteout.py`, a tangram README) was reviewed and not changed. Its fewest-step
  answers are right (3,780 cases against brute force), but a solved grid is
  reported as having no solution (`if solution:` should be
  `if solution is not None:`), 5x5 runs out of memory, and the README's solve
  example fails.

## Decided

The page stays with the built-in solver (2026-12-23); see
[BLOCKING_QUESTIONS_PUSH.md](BLOCKING_QUESTIONS_PUSH.md). Difficulty words stay
as they are until real players have rated puzzles. Other choices, each with how
to undo it, are in [DECISIONS_PUSH.md](DECISIONS_PUSH.md).

## For you, one at a time

1. **Now: try it on your Mac and a phone** with the commands above. Is adding
   and building pieces clear, and do the sounds feel right? Recommended: note
   the first step that confuses, and change nothing else until then.
2. **Only when you want to publish:** merge `push/web-frontend` into `main`,
   which the page's GitHub link leads to and which does not have the command
   yet. Recommended: do it then, not before.

## Prompt for the next session

```
Project: puzzle-solvers. This repository is public. Base push/web-frontend.
Work on push/next. Read HANDOFF_PUSH.md, DECISIONS_PUSH.md and docs/WEB.md
first, and run the tests to record the baseline.

1. Here is what confused me or felt wrong on my Mac and phone: [fill in].
2. Reproduce in WebKit a new release taking over while the old page loads, and
   fix it if it can leave a broken page.
3. Fix the faults listed in HANDOFF_PUSH.md on push/leftovers-2026-12-23, on a
   branch cut from it, if I say I want that code kept.

The page stays with the built-in solver; don't change that.
Keep the licence as it is. Mention no other project of mine. Don't publish or
deploy. End by pushing an updated HANDOFF_PUSH.md and a summary of five lines.
```

# Handoff

Nothing was published or deployed, no pull request was opened, and the licence
is unchanged.

## Branches

| branch | from | holds |
|---|---|---|
| `push/sat-backend` | `claude/generalize-solvers` | steps 1-5 as first delivered, ending at `24b4d71` |
| `push/web-frontend` | `push/sat-backend` | everything: the above, part 2, step 6, later fixes, and this file |

Fixes made after `24b4d71`, including to steps 1-5, are only on
`push/web-frontend`. Use that branch.

## Done

| step | what | evidence |
|---|---|---|
| 1 | SAT backend for Numberlink behind the same interface; python-sat optional, search stays the default without it | `13c6ce6`, `ead8809` |
| 2 | Backends cross-checked | `python tools/crosscheck.py --count 6000 --seed 1` at `24b4d71`: 6,000 puzzles up to 8x8 (3,899 unsolvable, 1,666 unique, 435 several), **0 mismatches**. Not rerun since |
| 3 | Unique 10x10, 12x12, 14x14 from a seed; median/worst 0.01/0.06 s, 0.05/0.28 s, 0.56/2.84 s over seeds 0-49 with python-sat. Now also without it (`f4cc96a`): 14x14 median 20 s, worst 92 s | README "Large grids" |
| 4 | `pack` and `check-pack`: easy to hard, rating, solution, proof of uniqueness, same seed same bytes. Now builds without python-sat too | `tests/test_pack.py` |
| 5 | The old score does **not** order large puzzles well; a score averaged over 8 orientations is what packs use | [docs/RATING.md](docs/RATING.md) |
| 6 | Star Battle: solve, count, check, rate, generate, level packs | `9fcb3b9`, `f4cc96a`; README "Star Battle" |
| 7-12 | The web page, with all three puzzle types | [docs/WEB.md](docs/WEB.md); [docs/screenshots/](docs/screenshots) |

Added since the first handoff:

- **Sound and movement** on the page ([docs/WEB.md](docs/WEB.md#sound-and-movement)).
- **A clearer set-up** (`0edc9f8`): shapes are added by their picture, "Draw
  your own" opens a drawing grid, counts have − and +, three steps and a "next
  tap" line, and the command line text is under **Advanced** with a link to the
  repository.
- **Star Battle on the page** (`0ce6ce6`), with "Make one for me".

**Tests:** 238 Python tests passed at `c45b414` (184 at the start of the last
session). The whole browser suite: **340 passed, 4 skipped by design, 0 failed**
at `f4cc96a`, in Chromium, Firefox, WebKit and two phone profiles. After that
run only pack building, the command line and the update test changed; the update
test was rerun (12 of 12 passed) and checked to fail if a release takes over too
early. Page figures: 4.85 MB first download, ready in 2.4 s locally and 10.2 s
at 5 Mbit/s.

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

Fresh reviewers were asked to prove the work wrong. What the later rounds found,
all fixed unless listed under "Not done":

| what was reviewed | the worst it found |
|---|---|
| Star Battle library | an unfilled placeholder in the README; large puzzles slow or failing; tests that passed with the checker broken |
| the new piece set-up | a shared link could put a shell command into the text the page offers to copy; tall pieces could not be swiped |
| those fixes | control characters in a label could still run something pasted into a terminal; pictures hidden on narrow phones |
| earlier fix commits and merges | packs repeated a puzzle under other letters and `check-pack` accepted it; merges were clean |
| the decision log | the 100-square limit without python-sat no longer had a reason; most one-star puzzles gave a star away; older python-sat could build no pack; three false claims in the docs |
| Star Battle on the page | cancelling "Make one for me" after an answer left the page saying it was still making |
| the last changes | large packs and `--generate 14x14` still stalled without python-sat; a test change of mine had loosened what it proved |

The fixes from the last row (`c45b414`) were not reviewed again.

## Not done

- **Not checked:** a real phone, a Mac, real Safari, a real screen reader, a
  real web host. Nobody has heard the sounds or watched the movement: the tests
  count what the page starts. Whether the new piece set-up is clear to a person
  has not been tried on one. Difficulty scores have never been compared with how
  long people take. The python-sat build of the page was only tried briefly.
- **Known, not fixed:**
  - A drawing grid grows left or up only after **Done** and **Edit shape**.
  - Piece letters can skip (a, b, c, f) after pieces are removed or merged, and
    can differ from the command line's when a paste listed identical pieces
    apart. The placements are the same.
  - **Copy text** copies the arguments, not the full command.
  - `check-pack` on a hostile file can use close to 1 GB of memory.
  - The search backend can take minutes on some unsolvable 8x8 puzzles without
    the fill rule.
  - In WebKit a new release can take over while the old page is still loading,
    so one visit might mix old and new files; a reload puts it right. Seen only
    as the early takeover, never as a broken page.
  - Without python-sat, `numberlink -g`, `solve()`, `count()` and `rate()` use
    the plain search on large grids, which can take minutes. Pass
    `--backend builtin` or `backend="builtin"` (`rate()` has no such choice).
  - One-star Star Battle boards from 12x12 up have many two-square regions,
    which makes them easier.

## Decided

The page stays with the built-in solver (2026-12-23); see
[BLOCKING_QUESTIONS_PUSH.md](BLOCKING_QUESTIONS_PUSH.md). Other choices, each
with how to undo it, are in [DECISIONS_PUSH.md](DECISIONS_PUSH.md).

## Open questions, with recommended answers

1. **Is adding and building pieces clear now?** Recommended: try it on the Mac
   and a phone, and say which step still confuses.
2. **Do the sounds and timings feel right?** Recommended: listen before changing
   anything. Pitch, loudness and length are in `web/juice.js`.
3. **Difficulty words.** They are round numbers, not calibrated, and not
   comparable between types: tiling boards from 6x6 to 10x10 never scored below
   "medium", while small ones score "easy" or "very easy". Recommended: leave
   them until real players have rated some puzzles.
4. **Before publishing:** merge `push/web-frontend` into the default branch,
   which the page's GitHub link leads to and which does not have the command
   yet. Recommended: also send the page's content security policy as a header
   from the host.

## Prompt for the next session

```
Project: puzzle-solvers. This repository is public. Base push/web-frontend.
Work on push/next. Read HANDOFF_PUSH.md, DECISIONS_PUSH.md and docs/WEB.md
first, and run the tests to record the baseline.

1. [Say what was confusing about adding pieces, if anything still is.]
2. Difficulty words: show only the score for tiling on the page and the command
   line, unless I say otherwise.
3. Say in words, on the page and the command line, when two Numberlink pairs
   have all four ends on the rim in alternating order, so can never be joined;
   cross-check it against the search.
4. Time the page's solve, rating and "Make one for me" on a slow processor
   (CPU throttling in Chromium) and lower its size limits if they take too long.

The page stays with the built-in solver; don't change that.
Keep the licence as it is. Mention no other project of mine. Don't publish or
deploy. End by pushing an updated HANDOFF_PUSH.md and a summary of five lines.
```

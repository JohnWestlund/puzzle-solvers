# Handoff

Nothing was published or deployed, no pull request was opened, nothing went
into `main`, and the licence is unchanged.

## Branches

| branch | from | holds |
|---|---|---|
| `push/sat-backend` | `claude/generalize-solvers` | steps 1-5 as first delivered, ending at `24b4d71` |
| `push/web-frontend` | `push/sat-backend` | **everything**: the above, part 2, step 6, later fixes, and this file. Use this one |
| `claude/zealous-edison-0mep5g` | `push/web-frontend` | where the edge check was built (merged back), and now [patches/](https://github.com/johnwestlund/puzzle-solvers/tree/claude/zealous-edison-0mep5g/patches) with fixes for `push/leftovers-2026-12-23` |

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

**Tests** (2026-12-25, code at `77b1979`): 252 Python tests passed. The whole
browser suite, in Chromium, Firefox, WebKit and two phone profiles: **350
passed, 6 skipped by design, none failed**. Page figures: 4.86 MB first
download, ready in 1.9 s locally and 10.2 s at 5 Mbit/s.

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

All of those are fixed. On 2026-12-25 the last two small fixes (`7aa5506`) were
reviewed: the fallback held, but "works offline" could still be claimed while
lost files were on their way back. Fixed in `77b1979`, with a test that fails on
the old code. That final form was tried by the reviewer who proposed it, not by
another.

## Look, pictures and wording (2026-12-25)

The page is now a dark terminal theme (see DECISIONS_PUSH.md for how to undo).
Three fresh reviews looked at the wording, the pictures and the finished change.
Fixed: statements on the page that were not true (result and status messages,
which Star Battle boards it can make), star and letter legibility on small
squares, the focus ring on yellow pieces, tap targets under 40 px, sideways
scrolling after a long error, and colours too alike for red-green colour blindness.

**Proposed and not done, worst first.** Pictures:

1. No link preview or home-screen icons (`og.jpg`, `favicon.png`,
   `apple-touch-icon.png`, `icon-512.png`). The preview needs the page's public
   address, so make it an option of the build, not a line in the repository.
2. The icon reads as the digit 2. A path between two dots with a star would say
   more.
3. The pieces list says "Piece c"; on the solved board its three copies are
   C, D and E.
4. Grid lines still cut through placed pieces.
5. A pasted label of more than three characters spills out of its disc.
6. Colours repeat after twelve pairs or regions.

Wording (none of it untrue, so left for you):

1. "Difficulty: hard" sounds like hard for a person; it counts the solver's work.
2. "Next tap places G." appears when every letter already has its pair.
3. Nowhere does it say that paths never cross.
4. "Remove 8." would be clearer as "The pieces have 8 too many."
5. "The solver could not start" gives no next step: add "Reload the page."
6. "paint as many regions as rows": "as there are rows".
7. "Make one for me": "Make a puzzle".
8. "swiping a grid too big to show whole moves it" is stilted.
9. "Copy text" copies only the puzzle: "Copy puzzle text".
10. "10 regions: all there.": "10 of 10 regions."
11. Licences page, "The files you downloaded": "The files your browser loads".

**Before publishing:** the "command line" link goes to the default branch, which
does not hold this code until it is merged. A shared top bar, footer, canonical
link and skip link are not here; they belong to wherever the page is published
(a skip link must not overwrite a puzzle link in the address).

**Nobody checked:** a real phone, Mac, Safari or screen reader, real Windows high
contrast, or the sounds.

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
- **WebKit after a dropped connection:** its first page load can fail with an
  "internal error", and a reload works. It does the same with no service worker,
  so it is the engine (seen in Playwright's build on Linux), not the page.

## Tangram and bad input (2026-12-26)

Two side branches, neither merged:

- `push/tangram-bad-input`, cut from `push/web-frontend`: the tiling command line
  (which `tangram.py` runs) and the page answer bad input with a reason instead
  of a traceback, a hang, or solving something other than what was typed.
- `push/leftovers-fixes`, cut from `push/leftovers-2026-12-23`: the patch
  described below, now applied, and the same for the old `tangram.py`.

**When merging:** both change `tangram.py`. On `push/web-frontend` it is only a
few lines that call the library, so keep that version and drop the old script's.
The patch and the "still there" sentence below are out of date.

## The leftovers branch

`push/leftovers-2026-12-23` is unchanged. Its three faults are fixed in a patch
on `claude/zealous-edison-0mep5g`
([how to apply it](https://github.com/johnwestlund/puzzle-solvers/blob/claude/zealous-edison-0mep5g/patches/README.md)),
not on a branch of their own because no prompt has named one:

- `whiteout.py`: a solved grid is reported as solved; 5x5 and far larger grids
  solve at once. Same answers as the old search on 12,090 grids it could finish.
- `tangram.py`: pieces near the bottom of the board were never tried, so solvable
  boards could be reported unsolvable; the board width was read as hexadecimal.
- `README.tangram.md`: its pieces covered 32 of 35 squares, so a domino and a
  single square were added; code fences and one unescaped example fixed.

A fresh reviewer checked 54,000 `whiteout` grids and 248,000 `tangram` puzzles
against independent solvers without a wrong answer. Older faults it found and
that are still there: `tangram.py` crashes on an empty piece or on an unreadable
piece that is not last, and silently leaves out an unreadable last one; some very
large `whiteout` grids have too many answers to compare and are refused unless
one or two toggles solve them.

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

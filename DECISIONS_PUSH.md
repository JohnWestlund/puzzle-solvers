# Decisions made without asking

Each entry: what, why, how to undo.

## Branches

- **What:** work is on `push/sat-backend` (from `claude/generalize-solvers`),
  then `push/web-frontend`.
- **Why:** the task names these branches.
- **Undo:** nothing to undo; neither branch is merged anywhere.

## Step 1: SAT backend

- **What:** with python-sat installed, `backend="auto"` picks SAT for solving
  and counting. It picks the search solver when python-sat is absent, when the
  caller passes `stats=` (the search's counters), for `rate()`, and inside the
  existing `generate()`.
- **Why:** SAT is much faster on big grids. Ratings and seeded puzzles must not
  change depending on what happens to be installed.
- **Undo:** change the two lines that resolve `"auto"` in
  `Numberlink.solutions`.
- **What:** the SAT engine is fixed to CaDiCaL 1.5.3 (`cadical153`).
- **Why:** it supports a conflict budget, and one fixed engine repeats its
  answers from run to run.
- **Undo:** change `numberlink_sat.ENGINE`.
- **What:** added `pyproject.toml` so that python-sat can be an extra
  (`pip install '.[sat]'`). No licence field; `LICENSE` is unchanged.
- **Why:** the repository had no packaging file to declare an extra in.
- **Undo:** delete the file.

## Step 2: cross-check

- **What:** both backends now start with `Numberlink.parity_ok()`, a
  checkerboard count that proves some puzzles unsolvable in O(cells).
- **Why:** the cross-check stalled on 7x8 and 8x8 puzzles with one or two
  pairs on a nearly empty board: the search ran for more than 10 minutes on a
  puzzle with no solution. SAT needed 36 s for the same shape at 14x14. The
  test is exact, so no solvable puzzle is affected.
- **Undo:** delete the two `parity_ok()` calls.
- **What:** because the shortcut is shared, the cross-check also runs the SAT
  model without it (`shortcut=False`) on every puzzle it rejects.
- **Why:** so the shortcut cannot hide a disagreement.

- **What:** after review, the cross-check also compares the two solutions when
  unique, runs the raw search on parity-rejected grids up to 36 cells, and adds
  a "crossed" near miss that passes parity. Raw search is not run on bigger
  rejected grids.
- **Why:** there it can run for hours; the raw SAT model covers them all.
- **Undo:** raise `RAW_SEARCH_CELLS` in `tools/crosscheck.py`.
- **Known limit:** the search backend can take several minutes on some
  unsolvable 8x8 puzzles without the fill rule (the parity test does not apply
  to those). SAT answers them in under a second.

## Step 3: large generator

- **What:** above 81 open cells `generate()` uses a new path cover
  (`mixed_cover`) and keeps drawing until one has a unique solution. Up to 81
  cells it is unchanged, so old seeds give the same puzzles.
- **Why:** the old cover could not get down to the wanted number of paths at
  12x12 and above (no success in 200 tries). Rejection sampling on an exact
  yes/no verdict also means a seed gives the same puzzle whichever solver
  answers.
- **Undo:** remove the `cells > LARGE` branch in `generate()`.
- **What:** without python-sat, unique puzzles over 100 cells raise
  `ImportError`.
- **Why:** the standard-library uniqueness test did not finish ten 12x12 seeds
  in 10 minutes. At 10x10 it usually works (10 pairs: worst of 200 seeds 5 s),
  but with few pairs it can take a minute (6 pairs: median 48 s).
- **Undo:** remove the check; it will run, very slowly.

## Step 4: level packs

- **What:** `--count` means puzzles of each size. Level i of a size has its own
  seed, so a larger count only adds puzzles.
- **Undo:** `pack.build`.
- **What:** the uniqueness proof is a DRUP proof over the puzzle's SAT model,
  trimmed, checked by about 150 lines of standard-library code (`rup.py`,
  `certify.py`). CaDiCaL 1.0.3 writes it.
- **Why:** a look-ahead proof tree was tried first and needed more than
  200,000 trials on every 14x14 puzzle. DRUP is a standard format.
- **Cost:** about 100 KB per 14x14 level (largest of 12 seen: 270 KB); making
  one takes 8 s on average and checking it 4 s in pure Python.
- **Undo:** replace `certify.py`; `pack.py` only calls `prove` and `verify`.
- **What:** building a pack needs python-sat; checking one does not.
- **What:** a pack's bytes are repeatable for one python-sat version
  (1.9.dev27 here). Another version could write a different, equally valid
  proof or a different conflict count.
- **Undo:** pin the version in `pyproject.toml`.

## Step 5: difficulty

- **What:** packs rate by SAT effort averaged over 8 orientations; `rate()` is
  unchanged.
- **Why:** docs/RATING.md. It is not validated against people.
- **Undo:** `pack.build` calls `difficulty.rate` and `difficulty.order` only.

## Fixes after review

- **What:** `Numberlink.check` and `Tiling.check` accept only whole-number
  cells; `check-pack` also requires the pack to hold what its header says.
- **Why:** a review forged a pack for a puzzle with no solution using
  half-cells.
- **What:** tiling scores now draw every piece one fixed way before counting,
  so some tiling scores differ from the first version.
- **Why:** redrawing a piece changed the score by up to 1.3.

## Part 2: the web page

- **What:** the page solves with `puzzlesolvers/cdcl.py`, a small SAT solver
  written for this (about 250 lines, standard library), not with python-sat.
  `python tools/build_web.py --engine python-sat` builds the other way.
- **Why:** the WebAssembly python-sat wheel has Lingeling compiled in, whose
  licence does not permit putting it on a website. See
  BLOCKING_QUESTIONS_PUSH.md. The owner confirmed on 2026-12-23 that the page
  stays with the built-in solver.
- **Cost:** much slower on large or hopeless puzzles; difficulty numbers are
  close to, but not the same as, the command line's with python-sat (the page
  matches `--backend builtin`).
- **Undo:** build with `--engine python-sat`, or make that the default in
  `tools/build_web.py`.
- **What:** `puzzlesolvers/webapi.py` is the one door between page and library:
  JSON in, JSON out, with size limits (30 squares a side, 200 pieces).
- **What:** Pyodide is pinned to 314.0.8 and downloaded by the build (SHA-256
  checked) rather than committed. The build trims unused modules from Python's
  library and ships that and the WebAssembly pre-compressed; `web/worker.js`
  unpacks them.
- **Why:** smaller repository and download. The browser tests run the trimmed
  copy.
- **Undo:** `UNUSED` and `UNUSED_WITHOUT_WHEELS` in `tools/build_web.py`. If
  the library starts importing one of those modules, the browser tests fail
  with `ModuleNotFoundError`; take it off the list.
- **What:** the page has no "use any number of pieces" switch: every piece
  given must be used, as on the command line.
- **What:** difficulty is worked out automatically up to 144 open squares
  (Numberlink) or 48 (tiling), and by a button above that.
- **Why:** rating the 10x6 pentomino board takes about ten minutes with the
  built-in solver, while solving it takes under a second.
- **Undo:** `RATE_AT_ONCE` in `web/app.js`.
- **What:** `playwright` 1.63.0 is a development dependency in
  `tests/web/package.json`. Firefox and WebKit were run in Microsoft's
  Playwright container image, because this machine only had Chromium.
- **What:** licence texts in `web/licences/` were copied from CPython's source
  release, Debian/Ubuntu packages and the python-sat source release.
- **What:** both commands gained `--difficulty`, which prints the score the
  page shows; `tiling` also gained `--backend auto|builtin` for it.
- **Why:** `-v` prints a different, older rating on small grids, so the command
  line had no way to show the page's score.
- **Undo:** delete `_print_difficulty` and the two options in
  `puzzlesolvers/cli.py`.
- **What:** size warnings start above 18x18 (Numberlink) and 24x24 (tiling).
- **Why:** docs/WEB.md has the timings. Puzzles with no solution can be slow at
  much smaller sizes, so a solve running 10 seconds says so.
- **What:** on a touch screen, a grid too big to show whole pans when swiped,
  and drag-painting is off for it.
- **Why:** otherwise the off-screen squares could not be reached.
- **Step 6 (a new puzzle type) was left out**, as the task says to do rather
  than run short on the page.

## Sound and movement on the web page (2026-12-23)

- **What:** the effects live in `web/juice.js`; `web/app.js` only says which
  squares snap and when a puzzle is ready.
- **Why:** a later puzzle type then needs only its list of replay steps and its
  readiness rule.
- **Undo:** remove the import and the calls; nothing else depends on it.
- **What:** sounds are made with the Web Audio API: a click is 620 Hz for
  30 ms, a tick is half as long and half as loud, "ready" is 523 then 784 Hz.
- **Why:** no audio files to ship or license.
- **Undo:** `click`, `tick` and `notes` in `web/juice.js`.
- **What:** a drawn piece locks in when the finger or mouse button is released
  outside it, or a key is pressed outside it. Undrawing a square ticks too.
- **Why:** there is no "done" button, and a release, unlike a press, is not
  also the start of a swipe.
- **Undo:** `lockIn` in `web/app.js`.
- **What:** making the grid smaller ticks once, like making it larger.
- **What:** in tiling the two "ready" notes start 120 ms after the last change,
  so that they do not sound on top of the piece's click.
- **What:** "Show all" is a button that appears only while an answer is being
  shown.
- **What:** `finished` in the browser tests now also waits for the replay to
  end, and `agreement.spec.mjs` runs with reduced motion, which skips it.
- **Why:** the old tests read the finished grid. No assertion was removed or
  weakened.
- **What:** "Show all" floats at the foot of the screen during a replay.
- **Why:** beside Solve it was far off screen on a phone with many pieces, and
  its appearing moved what was under it.
- **Undo:** the `#show-all` rule in `web/style.css`.
- **What:** room is kept beside Solve for "Ready to try", and after the count
  line for the check mark.
- **Why:** so that nothing moves when they appear.
- **What:** taking something away (a letter, a piece, clearing the grid) lights
  Solve if what is left is ready, but plays no notes.
- **What:** once the solver has loaded, the light stays on while a new one
  starts after a cancel.

## Step 6: Star Battle (2026-12-23)

- **What:** the new puzzle type is Star Battle, in `puzzlesolvers/starbattle.py`,
  with a command, level packs, rating and uniqueness proofs.
- **Why it gives a player's code the most to do:** the whole input is a small
  grid of letters; a plain search is twenty lines and works on small boards; and
  from there each better idea pays off visibly (count stars per row, column and
  region; use 2 x 2 blocks; notice that n regions lie inside n rows). Nothing
  about it is special to the library, so `check` can judge any program's answer.
- **Why it fits:** it needs no new search. Rows, columns and regions are exact
  cover columns that need `stars` covers, and "no two stars touch" is one
  capacity-1 column per 2 x 2 block.
- **Also considered:** Sudoku (its solving code is well known), Nonograms,
  Akari and Slitherlink (they do not fit exact cover).
- **What:** built on `push/web-frontend`, the branch with all earlier work,
  and not on `push/sat-backend`.
- **Undo:** remove the module, its command and its branches in `pack.py`,
  `difficulty.py` and `certify.py`. The web page offers it (next entries).

## Web page: clearer set-up (2026-12-23)

Feedback from trying the page at 9565d60: not intuitive, above all adding and
building pieces; put the command line text under "Advanced" and say it is for
the tool on GitHub. Which steps were confusing was not said, so these are
judgement calls.

- **What:** shapes are added by tapping their picture, not by name in a list;
  "Draw your own" is a button, not the last entry of that list; a piece shows as
  a picture and opens into a drawing grid only while it is being edited (drag to
  draw, "Done" to close); counts have − and +; a three-step list and a "next
  tap" line; keyboard help folded away. Added the two 3-square shapes.
- **Kept:** every sound and movement, and what triggers them.
- **Command line:** under "Advanced", with the full command. "Copy link" stays
  outside, because sharing is not a command line thing.
- **GitHub link:** to the repository itself, not a branch, so it stays right
  after merging. Until then the default branch does not have the command.
- **Undo:** revert the commit; the solver and the link format are unchanged.

## Star Battle on the web page (2026-12-23)

- **What:** added as a third type, with painting and "Make one for me" (up to
  12x12 with one star, 10x10 with two: larger takes minutes in a browser).
- **Why:** the other work was done and tested; a type that only the command line
  offers is the one a player would miss.
- **Undo:** revert 0ce6ce6 and the fixes after it that touch `web/`.

## Changes after an adversarial review of these decisions (2026-12-23)

- **Big puzzles without python-sat.** The limit of 100 squares, and packs
  needing python-sat, came from measurements made before `cdcl.py` existed.
  Both now use it when python-sat is absent: the same puzzles from the same
  seeds, but slower (14x14: median 20 s, worst 92 s), and packs with their own
  ratings and longer proofs. **Undo:** restore the refusals in
  `numberlink.generate` and `cli.pack_main`.
- **No one-square regions in one-star Star Battle.** Most puzzles had one, and
  each is a star given away. Large boards now grow more unevenly to stay quick,
  so they have more two-square regions. This changes what a seed gives.
  **Undo:** `smallest` and `uneven` in `starbattle.generate`.
- **python-sat at least 1.9.dev16:** older releases write proofs with steps
  missing, and every pack build failed.
- **Difficulty words left as they are**, for the owner to decide. They are round
  numbers: not calibrated against people, not comparable between types (tiling
  boards of 6x6 to 10x10 never scored below "medium"). Recommended: keep the
  words for Numberlink and Star Battle and show only the score for tiling, or
  set the bands once real players have rated some puzzles.
- **The uniqueness proof** is checked against the same model that the solver
  solved: it shortens what must be trusted (the solver is not) but is no second
  opinion on the model. The second opinion is the plain search, which the tests
  compare with on small grids.

## Crossing pairs on the edge

- **What:** both backends answer "no solution" at once, with the reason, when
  two pairs' ends take turns around the edge of the grid. Ends inside the grid,
  and edges made by walls, are left to the search.
- **Why:** two pairs at opposite corners of an empty 10x10 ran both backends
  past 30 seconds, and anyone can draw that.
- **Undo:** `git revert -m 1` on "Merge the check for pairs that would have to
  cross". It was built on `claude/zealous-edison-0mep5g`.

## After the review of the last fixes (2026-12-23)

- **The default without python-sat stays the search**, as the task asked, also
  for large grids where it can take minutes; `numberlink -g` now says to pass
  `--backend builtin`. Only packs and `--generate` choose the built-in solver
  themselves. (An earlier commit's title said nothing large fell back to the
  search: that was too broad.) **Undo / change:** make `auto` choose `builtin`
  above `LARGE` in `Numberlink.solutions`.
- **The offline copy is all or nothing:** each script, style and data file is
  checked against the release's hash, and the pages travel inside `sw.js`. A host
  that rewrites scripts or styles keeps returning visitors on the release they
  have; `tools/check_release.py` finds that after an upload. **Undo:** drop
  `integrity` in `web/sw.js`, or fetch the pages again instead of `PAGES`.
- **Difficulty words stay**, tiling included: the case for hiding them rested on
  a sentence that was too broad (small tiling boards do score "easy").

## The look (2026-12-25)

- **Dark terminal theme only**, replacing the light and dark pair: monospace from
  the system, each half of the page a window with a title bar, one purple accent
  (`#d2a8ff`), twelve brighter piece colours spaced further apart,
  also as seen with red-green colour blindness. No font or
  other file was added. Contrast was measured, not judged by eye: piece letters
  are at least 5:1 on their colour, control edges 3:1. **Undo:** take
  `web/style.css` and `web/icon.svg` from the commit before this note's;
  **another accent:** change `--accent` in
  `web/style.css` and the path colour in `web/icon.svg`.

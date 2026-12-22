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
  in 10 minutes. 10x10 works (worst of ten seeds 0.62 s).
- **Undo:** remove the check; it will run, very slowly.

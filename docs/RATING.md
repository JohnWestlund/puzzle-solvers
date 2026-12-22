# Difficulty at large sizes

**Short version.** `rate()`, the original score, does not order puzzles
sensibly from about 10x10 up, and at 14x14 the search behind it needed more
than 100,000 states on every puzzle tried. Level packs use a different score:
SAT effort averaged over all eight orientations (`puzzlesolvers.difficulty`).
It is repeatable, other SAT engines order puzzles much the same way, and it
grows with size. **It has not been compared with how long people take**,
because no such data exists here.

## What was tested

There are no human solve times, so the first test uses something any useful
score must do: a puzzle that has been rotated or mirrored, with its letters
renamed, is the same puzzle and should keep its place in the ordering.

`python tools/rating_study.py --sizes 6 8 10 12 14 --count 60` gives the rank
correlation between each measure of a puzzle and of its disguised copy
(1.00: same order; 0: noise). Puzzles come from `generate()`, seeds 0-59.

| measure | 6x6 | 8x8 | 10x10 | 12x12 | 14x14 |
|---|---|---|---|---|---|
| `rate()` score (plain search) | 0.99 | 0.88 | 0.64 | 0.63* | no score |
| one SAT run, conflicts | 0.99 | 0.77 | 0.55 | 0.52 | 0.67 |
| look-ahead rounds | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| puzzles where the search passed 100,000 states | 0/60 | 0/60 | 0/60 | 38/60 | 60/60 |
| puzzles look-ahead alone could not finish | 0/60 | 1/60 | 22/60 | 52/60 | 57/60 |

\* The search was stopped after 100,000 states and such puzzles were all counted
as equally hard, so from 12x12 this is the order of a capped score. It moves
with the cap (0.46 at 30,000, 0.30 at 10,000), and among the 15 pairs at 12x12
where both copies finished it is 0.45.

Look-ahead figures are unchanged by disguise by construction. That makes them
consistent, not right: from 12x12 they mostly describe the part of the puzzle
before the point where look-ahead gives up.

## What does order them

`--reference --count 100` takes as reference the mean log2(1 + SAT conflicts)
over all eight orientations, and asks how repeatable it is (two halves of the
eight against each other) and how well single measurements predict it.

| size | reference vs itself | one SAT run | `rate()` | look-ahead effort | look-ahead rounds | left undecided |
|---|---|---|---|---|---|---|
| 6x6 | 0.99 | 1.00 | 0.65 | 1.00 | 0.99 | - |
| 8x8 | 0.80 | 0.87 | 0.73 | 0.95 | 0.93 | 0.12 |
| 10x10 | 0.71 | 0.74 | 0.64 | 0.81 | 0.50 | 0.71 |
| 12x12 | 0.78 | 0.73 | - | 0.23 | -0.19 | 0.54 |
| 14x14 | 0.94 | 0.89 | - | -0.02 | -0.27 | 0.27 |

"Reference vs itself" compares means of four; the score uses all eight, so it
is somewhat steadier than that column.

The table's last column in the tool's output, "stuck+undecided" (puzzles
look-ahead cannot finish ranked last, by how much is left), reads 1.00, 0.95,
0.87, 0.55 and 0.27.

This shows that the average is repeatable, not that it is right: the reference
is the same quantity as the score. A check that is not true by construction is
to count the conflicts with other SAT engines, which search differently
(`--engines numberlink` or `--engines tiling`), and compare the order:

| puzzles | cadical195 | glucose4 | minisat22 |
|---|---|---|---|
| Numberlink 8x8, 100 | 0.99 | 0.96 | 0.96 |
| Numberlink 10x10, 100 | 0.97 | 0.95 | 0.94 |
| Numberlink 12x12, 100 | 0.95 | 0.93 | 0.91 |
| tiling 5x5, 60 | 0.99 | 0.91 | 0.90 |
| tiling 6x6, 60 | 0.98 | 0.95 | 0.95 |
| tiling 8x8, 60 | 0.99 | 0.96 | 0.95 |

Reading it:

- Averaged SAT effort is a stable property of a puzzle, not a quirk of one
  engine.
- Up to 10x10 it tends to agree with look-ahead, a method people actually use,
  where look-ahead finishes. At 10x10 the correlation with look-ahead rounds is
  about 0.8 on the puzzles it finishes and negative on the third it does not.
  That agreement is the only support from outside SAT solving.
- From 12x12 the two part company, because look-ahead no longer finishes.
  What people find hard there is not settled by any of this.

The score also rises with size, as it should (100 puzzles each; `--growth`):

| size | median score | middle half | look-ahead stuck | time to rate, median / worst |
|---|---|---|---|---|
| 6x6 | 0.00 | 0.00 - 0.00 | 0% | 0.01 / 0.02 s |
| 8x8 | 3.13 | 0.00 - 3.93 | 1% | 0.03 / 0.08 s |
| 10x10 | 5.50 | 4.54 - 6.47 | 32% | 0.08 / 0.16 s |
| 12x12 | 8.11 | 7.40 - 9.08 | 87% | 0.29 / 0.84 s |
| 14x14 | 10.99 | 10.10 - 11.83 | 96% | 0.95 / 5.34 s |

At 6x6 most puzzles score 0 (solved without a single wrong turn); look-ahead
rounds break those ties.

## Tiling

Turning, mirroring, renaming or redrawing pieces leaves a tiling score exactly
as it was, and other engines agree on the order (table above). Nothing else was
measured for tiling. Rating large tiling boards is slow: the 10x6 board with
all twelve pentominoes takes over two minutes, mostly in look-ahead.

## What would settle it

Record solve times or give-ups from players on a few hundred puzzles from the
packs, then fit a score to them. The pack's `rating` carries the SAT figures
and the look-ahead figures, so either can be refitted without rebuilding the
puzzles.

`rate()` itself is unchanged, so existing callers see the same numbers.

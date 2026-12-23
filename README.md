# puzzle-solvers

Solve, check, rate and generate grid puzzles. One small library, standard
library only (Python 3.10+), with a shared core:

| Module | What it does |
|---|---|
| `puzzlesolvers.gridfmt` | The run-length grid text format every puzzle reads and writes |
| `puzzlesolvers.core` | Search statistics, difficulty `Rating`, `ramp()` to order puzzles easy to hard |
| `puzzlesolvers.exact_cover` | Algorithm X with column capacities (the engine behind tiling, and Sudoku-style puzzles) |
| `puzzlesolvers.tiling` | Polyomino tiling (was `tangram.py`): holes, piece counts, rotation and mirroring |
| `puzzlesolvers.numberlink` | Numberlink / Flow paths (was `connections.py`) |
| `puzzlesolvers.starbattle` | Star Battle: stars in every row, column and region, none touching |
| `puzzlesolvers.pack` | Level packs: unique puzzles, easiest first, each with a proof |
| `puzzlesolvers.certify`, `rup` | Make and check proofs that a solution is the only one |
| `puzzlesolvers.difficulty` | A difficulty score that holds up on large grids |
| `puzzlesolvers.deduce` | Solving by propagation and look-ahead |

Every puzzle type has the same interface:

```python
from puzzlesolvers import Numberlink

p = Numberlink.from_text("A,2,B.4.A,2,B")
p.solve()            # first solution, or None
p.count(limit=2)     # 1 means the puzzle is unique
p.check(solution)    # [] if valid, else a list of problems
p.rate()             # Rating(solvable, unique, nodes, guesses, max_guess_depth, size, score)
p.to_text()          # back to grid text
```

and a seeded, deterministic generator:

```python
import random
from puzzlesolvers import numberlink, tiling, ramp

flows = [numberlink.generate(random.Random(s), 7, 7, 7) for s in range(20)]   # all unique
boards = [tiling.generate(random.Random(s), 8, 6, holes=4, unique=True) for s in range(5)]
easy_to_hard = ramp(flows)
```

## Grid text format

Rows are separated by `.` (or `;`), tokens by `,`. A positive number `n` is n
open cells, a negative number `-n` is n walls (`0` is one wall), and any other
token is a label occupying one cell. Short rows are padded with walls. Numbers
are decimal. A grid starting with `-` needs a leading backslash in most shells.

`A,3,B.1,-1,3.A,4` is a 5x3 grid with one wall and endpoints A and B.

Coordinates are `(x, y)`: x is the column, y the row, `(0, 0)` top left.

## Command line

```
python -m puzzlesolvers numberlink -g 'A,2,B.4.A,2,B'          # solve
python -m puzzlesolvers numberlink -g '...' -m -1 -v           # all solutions + rating
python -m puzzlesolvers numberlink --generate 7x7 --pairs 7 --seed 3
python -m puzzlesolvers tiling -b '4.4' -p '2.2' '2.2'
python -m puzzlesolvers tiling -b '6.6.6' -p ... --rotate --reflect
python -m puzzlesolvers tiling --generate 8x6 --holes 4 --unique --seed 1
python -m puzzlesolvers starbattle --generate 8x8 --seed 1
python -m puzzlesolvers starbattle --generate 10x10 --stars 2 --seed 1
python -m puzzlesolvers starbattle -g 'A,A,A,A.B,B,B,A.C,C,D,D.C,C,D,D'
```

`connections.py` and `tangram.py` still work with their old options and call
the new code.

## Level packs

```
python -m puzzlesolvers pack numberlink --sizes 8x8 10x10 12x12 --count 10 --seed 1 -o pack.json
python -m puzzlesolvers pack tiling --sizes 6x6 8x8 --count 10 --seed 1 -o tiles.json
python -m puzzlesolvers pack starbattle --sizes 6x6 8x8 --count 10 --seed 1 -o stars.json
python -m puzzlesolvers check-pack pack.json
```

`--count` is per size. The file is JSON, one level per line, ordered easy to
hard, and the same arguments give the same bytes. Each level has the puzzle,
its rating, its solution and a proof that no other solution exists. Building
and checking need only the standard library. With python-sat building is much
faster; without it the ratings, and so possibly the order, differ, and the file
says `"engine": "builtin"`. The format
is described in `puzzlesolvers/pack.py`, the proof in
`puzzlesolvers/certify.py`, and the rating in [docs/RATING.md](docs/RATING.md).

In a game:

```python
import json
from puzzlesolvers import pack

levels = json.load(open("pack.json"))["levels"]
puzzle = pack.load_puzzle("numberlink", levels[0]["puzzle"])
puzzle.check(player_paths)          # [] when the player has solved it
```

## Large grids

Unique puzzles up to 14x14 take seconds or less with python-sat (seeds 0-49,
4-core cloud machine, Python 3.13):

| size | median | worst |
|---|---|---|
| 10x10 | 0.01 s | 0.06 s |
| 12x12 | 0.05 s | 0.28 s |
| 14x14 | 0.56 s | 2.84 s |

`python tools/bench_generate.py` repeats the measurement. A seed gives the same
puzzle without python-sat, more slowly (`--no-sat`, seeds 0-9): 12x12 median
0.8 s, worst 1.9 s; 14x14 median 20 s, worst 92 s. To solve grids this large
without python-sat, pass `backend="builtin"` (`--backend builtin`): the default
is then the plain search, which can take many minutes on one of them.

## Star Battle

Put `--stars` stars (1 unless you say otherwise) in every row, column and
region of a square grid, with no two touching, not even at a corner. A puzzle
is grid text whose labels name the regions, one for every square; a solution is
a list of `(x, y)` cells.

```python
import random
from puzzlesolvers import StarBattle, starbattle

p = StarBattle.from_text("A,A,A,A.B,B,B,A.C,C,D,D.C,C,D,D")
p.solve()                                  # [(2, 0), (0, 1), (3, 2), (1, 3)]
made = starbattle.generate(random.Random(1), 10, stars=2)   # one solution
```

It is here because it asks the least of a player's program to get started and
rewards the most after that. The input is a small grid of letters. A plain
search is about twenty lines and handles small boards. Each better idea then
pays off where you can see it: count the stars each row, column and region
still needs; treat each 2 x 2 block as holding at most one; notice that n
regions lying inside n rows use up those rows. `check()` judges any program's
answer and says what is wrong with it.

It also fits the exact cover engine with no new search code: a star is a row of
the matrix, rows, columns and regions are columns that need `--stars` covers,
and "no two stars touch" is one capacity-1 column per 2 x 2 block.

Generated puzzles have connected regions and exactly one solution. The
generator places the stars first, grows regions around them, and while a second
solution exists moves one of its squares into a neighbouring region.
`tools/bench_generate.py --stars 1 --sizes 8 10 12` times it.

Time to generate one (seeds 0-29, but 0-9 for three stars and 0-7 for two
stars at 12x12; 4-core cloud machine, Python 3.13):

| size | stars | median | worst |
|---|---|---|---|
| 8x8 | 1 | 0.03 s | 0.13 s |
| 10x10 | 1 | 0.37 s | 3.2 s |
| 12x12 | 1 | 1.3 s | 3.4 s |
| 14x14 | 1 | 2.0 s | 7.5 s |
| 10x10 | 2 | 0.28 s | 2.6 s |
| 12x12 | 2 | 39 s | 134 s |
| 12x12 | 3 | 0.6 s | 1.2 s |

Much larger gets slow: 16x16 with one star can take a few minutes, and 14x14 with
three stars may run far longer. With one star no region is a single square,
which would give its star away. From 12x12 (one star) or 11x11 (more) the
generator makes region sizes uneven. That keeps it fast but makes puzzles
easier: a 13x13 or 14x14 one-star board has about six two-square regions.

Apart from the 1x1 board, one star needs at least 4x4, two stars 8x8 and three
stars 12x12.

## How the solvers work

**Tiling** is exact cover: one column per board cell (covered once) and one
per piece type (covered `count` times). Algorithm X branches on the column with
the least slack. After a row is tried for a column it is excluded from that
column's later branches, so identical pieces never produce duplicate answers.
The 6x10 pentomino board solves in a fraction of a second; all 8 tilings of
3x20 take a few seconds.

**Numberlink** has two backends that give the same answers. `search` uses only
the standard library. `sat` needs the optional python-sat package
(`pip install '.[sat]'`) and is far faster on large grids. The default,
`auto`, takes `sat` when it is installed; choose with `backend=` or
`--backend`. `python tools/crosscheck.py` compares the two on random puzzles.
Before either starts, two checks that need no search reject some puzzles that
cannot work, and `why_unsolvable()` says which in words: a checkerboard count,
and two pairs whose ends take turns around the edge of the grid (their paths
would have to cross). The second matters because search can be very slow to see
it: two pairs at opposite corners of an empty 10x10 ran both backends past 30
seconds.

The SAT model has a variable per edge between cells and per (cell, label), and
forbids closed loops as the solver proposes them.

The search backend grows each path from both ends and always extends the most
constrained tip (a tip with one move is forced). It prunes only with exact
consequences of the rules, so it never loses a real solution:

- every unfinished pair can still join up through empty cells
- (fill) every empty region gets its own pair; a pair's remaining path lies in
  one region, so this is a bipartite matching
- (fill) every empty cell has at least two neighbours a path could use

Solutions are distinct *paths*. Two paths can colour the same cells only if a
path runs alongside itself, and such a puzzle is never unique anyway; the
generator never builds one.

**Ratings** from `rate()` come from the solver's own search: states visited, decision points
with more than one live option, and the deepest chain of stacked guesses.
`score = log2(1 + states) + 2 x deepest guess chain`. It orders puzzles of one
type (0 guesses means forced moves alone solve it); it is not a scale across
types. Above about 9x9 it stops being useful; see
[docs/RATING.md](docs/RATING.md).

## Web page

`web/` is a static page where you draw a Numberlink, tiling or Star Battle
puzzle and solve it in the browser with this library. `python tools/build_web.py` writes it to
`dist/web/`. See [docs/WEB.md](docs/WEB.md).

The library includes a small SAT solver of its own for places without
python-sat, such as the page: `--backend builtin`.

## Tests

```
python -m pytest
```

The Numberlink tests compare the solver with a brute-force search on 400
random small grids; the tiling tests check known counts (3x20 pentominoes: 8).

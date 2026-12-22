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
```

`connections.py` and `tangram.py` still work with their old options and call
the new code.

## Level packs

```
python -m puzzlesolvers pack numberlink --sizes 8x8 10x10 12x12 --count 10 --seed 1 -o pack.json
python -m puzzlesolvers pack tiling --sizes 6x6 8x8 --count 10 --seed 1 -o tiles.json
python -m puzzlesolvers check-pack pack.json
```

`--count` is per size. The file is JSON, one level per line, ordered easy to
hard, and the same arguments give the same bytes. Each level has the puzzle,
its rating, its solution and a proof that no other solution exists. Building
needs python-sat. Checking a pack needs only the standard library. The format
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

`python tools/bench_generate.py` repeats the measurement. Without python-sat
unique puzzles stop at 100 cells.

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
Before either starts, a checkerboard count rejects puzzles that cannot work.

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

`web/` is a static page where you draw a Numberlink or tiling puzzle and solve
it in the browser with this library. `python tools/build_web.py` writes it to
`dist/web/`. See [docs/WEB.md](docs/WEB.md).

The library includes a small SAT solver of its own for places without
python-sat, such as the page: `--backend builtin`.

## Tests

```
python -m pytest
```

The Numberlink tests compare the solver with a brute-force search on 400
random small grids; the tiling tests check known counts (3x20 pentominoes: 8).

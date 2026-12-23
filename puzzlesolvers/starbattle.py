"""Star Battle: put ``stars`` stars in every row, column and region of a grid
cut into regions, with no two stars touching, not even at a corner.

It is exact cover with column capacities and nothing else, so it runs on
:class:`~puzzlesolvers.exact_cover.ExactCover` with no search code of its own:

* one row of the matrix per square (a star put there)
* a primary column for each grid row, column and region, to be covered
  ``stars`` times
* a secondary column of capacity 1 for each 2 x 2 block

Two squares touch exactly when some 2 x 2 block holds both, so the blocks are
the whole no-touching rule.

The text of a puzzle is grid text whose labels name the regions, for example
``A,A,B,B.A,C,C,B...``. Every square belongs to a region; there are no walls.
A solution is a list of ``(x, y)`` cells.
"""

from __future__ import annotations

import random
from collections import Counter
import string
from typing import Iterator, Sequence

from . import deduce, gridfmt
from .cnf import CNF
from .core import Rating, SearchBudgetExceeded, SearchStats, is_cell
from .exact_cover import ExactCover

Cell = tuple[int, int]

_SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))


def _label(i: int) -> str:
    letters = string.ascii_uppercase + string.ascii_lowercase
    return letters[i] if i < len(letters) else f"r{i}"


def _writable(label: str) -> bool:
    """Whether grid text can carry this label and give it back."""
    try:
        return gridfmt.parse(label) == [[label]]
    except ValueError:
        return False


def _blocks(width: int, height: int) -> list[list[Cell]]:
    """The 2 x 2 blocks, cut to fit a grid one square wide or high."""
    return [[(x, y) for y in (by, by + 1) for x in (bx, bx + 1) if x < width and y < height]
            for by in range(max(1, height - 1)) for bx in range(max(1, width - 1))]


def _matrix(width: int, height: int, stars: int, regions: Sequence[Sequence[Cell]]) -> ExactCover:
    """Row number y * width + x of the matrix is a star at (x, y). Without
    ``regions`` the matrix gives every way to place stars by rows and columns."""
    columns: list[list] = [[("row", y), ("col", x)] for y in range(height) for x in range(width)]
    for i, cells in enumerate(regions):
        for x, y in cells:
            columns[y * width + x].append(("region", i))
    blocks = _blocks(width, height)
    for i, cells in enumerate(blocks):
        for x, y in cells:
            columns[y * width + x].append(("block", i))
    primary = {("row", y): stars for y in range(height)}
    primary.update({("col", x): stars for x in range(width)})
    primary.update({("region", i): stars for i in range(len(regions))})
    return ExactCover(columns, primary, {("block", i): 1 for i in range(len(blocks))})


class StarBattle:
    """``grid[y][x]`` is the label of the region square (x, y) belongs to.

    Regions need not be connected here (the solver does not care); the
    generator only makes connected ones.
    """

    def __init__(self, grid: Sequence[Sequence[str]], stars: int = 1):
        if not grid or not grid[0]:
            raise ValueError("empty grid")
        if any(len(row) != len(grid[0]) for row in grid):
            raise ValueError("rows of different lengths")
        if not all(isinstance(label, str) for row in grid for label in row):
            raise ValueError("every square needs a region label: no open squares or walls")
        if type(stars) is not int or stars < 1:
            raise ValueError("stars must be 1 or more")
        for label in {label for row in grid for label in row}:
            if not _writable(label):
                raise ValueError(f"the region label {label[:20]!r} cannot be written in grid text")
        self.grid = [list(row) for row in grid]
        self.stars = stars
        self.height, self.width = len(grid), len(grid[0])
        self.regions: dict[str, list[Cell]] = {}
        for y, row in enumerate(self.grid):
            for x, label in enumerate(row):
                self.regions.setdefault(label, []).append((x, y))

    # ---- text -----------------------------------------------------------
    @classmethod
    def from_text(cls, text: str, stars: int = 1) -> "StarBattle":
        return cls(gridfmt.parse(text), stars)

    def to_text(self) -> str:
        return gridfmt.format(self.grid)

    def render(self, solution=None, color: bool = False) -> str:
        """Each square shows its region; a ``*`` marks a star."""
        starred = set(map(tuple, solution or ()))
        wide = max(map(len, self.regions))
        colors = [f"\033[{n}m" for n in (41, 42, 43, 44, 45, 46, 101, 102, 103, 104, 105, 106)]
        order = {label: i for i, label in enumerate(self.regions)}
        lines = []
        for y, row in enumerate(self.grid):
            out = []
            for x, label in enumerate(row):
                text = label.ljust(wide) + ("*" if (x, y) in starred else " ")
                out.append(f"{colors[order[label] % len(colors)]}{text}\033[0m" if color else text)
            lines.append(" ".join(out).rstrip())
        return "\n".join(lines)

    # ---- solving --------------------------------------------------------
    def _balanced(self) -> bool:
        """Every row, column and region takes ``stars``, so their numbers must
        agree. Checked first: the search can be very slow to find this out."""
        return self.width == self.height == len(self.regions)

    def solutions(self, limit: int | None = None, stats: SearchStats | None = None,
                  rng: random.Random | None = None) -> Iterator[list[Cell]]:
        stats = stats if stats is not None else SearchStats()
        if not self._balanced():
            stats.visit(0)
            return
        matrix = _matrix(self.width, self.height, self.stars, list(self.regions.values()))
        for rows in matrix.solutions(limit, stats, rng):
            yield [(r % self.width, r // self.width) for r in rows]

    def solve(self, rng: random.Random | None = None):
        return next(self.solutions(limit=1, rng=rng), None)

    def count(self, limit: int | None = 2) -> int:
        return sum(1 for _ in self.solutions(limit))

    def rate(self) -> Rating:
        stats = SearchStats()
        for _ in self.solutions(limit=2, stats=stats):
            pass
        return Rating.from_stats(stats, size=self.width * self.height)

    def check(self, solution) -> list[str]:
        """Problems with a proposed solution ([] means it is valid). Rows and
        columns are numbered from 1 in the messages."""
        if not isinstance(solution, (list, tuple, set, frozenset)):
            return ["the solution is not a list of cells"]
        if not all(map(is_cell, solution)):
            return ["a star is not a pair of whole numbers"]
        cells = [tuple(c) for c in solution]
        problems = []
        if len(set(cells)) != len(cells):
            problems.append("a square is listed twice")
        found = set(cells)
        off = [c for c in found if not (0 <= c[0] < self.width and 0 <= c[1] < self.height)]
        if off:
            problems.append(f"{len(off)} stars off the grid")
            found -= set(off)
        for kind, size, axis in (("row", self.height, 1), ("column", self.width, 0)):
            for i in range(size):
                n = sum(1 for c in found if c[axis] == i)
                if n != self.stars:
                    problems.append(f"{kind} {i + 1} has {n} stars, not {self.stars}")
        for label, region in self.regions.items():
            n = len(found.intersection(region))
            if n != self.stars:
                problems.append(f"region {label!r} has {n} stars, not {self.stars}")
        for x, y in sorted(found, key=lambda c: (c[1], c[0])):
            for nx, ny in ((x + 1, y), (x - 1, y + 1), (x, y + 1), (x + 1, y + 1)):
                if (nx, ny) in found:
                    problems.append(f"the stars at row {y + 1}, column {x + 1} and row {ny + 1}, "
                                    f"column {nx + 1} touch")
        return problems

    # ---- clauses and deduction ------------------------------------------
    def placement_list(self) -> list[Cell]:
        """The squares in variable order: variable v is item v - 1."""
        return [(x, y) for y in range(self.height) for x in range(self.width)]

    def placement_vars(self, solution) -> list[int]:
        """The variables of the squares a solution puts stars in."""
        return sorted(y * self.width + x + 1 for x, y in solution)

    def _groups(self):
        """(variables, fewest, most): rows, columns, regions, then blocks."""
        var = lambda c: c[1] * self.width + c[0] + 1                       # noqa: E731
        k = self.stars
        lines = [[(x, y) for x in range(self.width)] for y in range(self.height)]
        lines += [[(x, y) for y in range(self.height)] for x in range(self.width)]
        lines += list(self.regions.values())
        groups = [([var(c) for c in cells], k, k) for cells in lines]
        groups += [([var(c) for c in cells], 0, 1) for cells in _blocks(self.width, self.height)]
        return groups

    def cnf(self) -> tuple[list[list[int]], int]:
        """The puzzle as clauses; variables 1..width*height are the squares,
        any further ones are counters. Returns (clauses, total)."""
        formula = CNF(self.width * self.height)
        if not self._balanced():
            formula.clauses.append([])
        for variables, low, high in self._groups():
            formula.count(variables, low, high)
        return formula.clauses, formula.n_vars

    def logic_model(self) -> deduce.Model:
        groups = [(vs, range(low, high + 1)) for vs, low, high in self._groups()]
        if not self._balanced():
            groups.append(([], (1,)))           # nothing can satisfy this
        return deduce.Model(self.width * self.height, groups)


# ---- generating ----------------------------------------------------------

def _neighbours(cell: Cell, size: int) -> list[Cell]:
    x, y = cell
    return [(x + dx, y + dy) for dx, dy in _SIDES if 0 <= x + dx < size and 0 <= y + dy < size]


def _connected(cells: set) -> bool:
    if not cells:
        return False
    start = next(iter(cells))
    seen, todo = {start}, [start]
    while todo:
        x, y = todo.pop()
        for dx, dy in _SIDES:
            near = (x + dx, y + dy)
            if near in cells and near not in seen:
                seen.add(near)
                todo.append(near)
    return len(seen) == len(cells)


def _grow(rng: random.Random, size: int, seeds: Sequence[Cell],
          uneven: int = 0) -> dict[Cell, int]:
    """Give every square to one of the seeds, each area in one piece. The higher
    ``uneven``, the more the areas differ in size."""
    if uneven:
        return _grow_uneven(rng, size, seeds, uneven)
    owner = {cell: i for i, cell in enumerate(seeds)}
    edge = [(near, i) for cell, i in owner.items() for near in _neighbours(cell, size)]
    while len(owner) < size * size:
        k = rng.randrange(len(edge))
        edge[k], edge[-1] = edge[-1], edge[k]
        cell, i = edge.pop()
        if cell not in owner:
            owner[cell] = i
            edge += [(near, i) for near in _neighbours(cell, size) if near not in owner]
    return owner


def _grow_uneven(rng: random.Random, size: int, seeds: Sequence[Cell],
                 uneven: int) -> dict[Cell, int]:
    """Like :func:`_grow`, but some areas get squares more often than others."""
    owner = {cell: i for i, cell in enumerate(seeds)}
    weight = [rng.random() ** uneven + 1e-3 for _ in seeds]
    edge = [_neighbours(cell, size) for cell in seeds]
    while len(owner) < size * size:
        live = [i for i in range(len(seeds)) if edge[i]]
        i = rng.choices(live, [weight[i] for i in live])[0]
        cell = edge[i].pop(rng.randrange(len(edge[i])))
        if cell not in owner:
            owner[cell] = i
            edge[i] += [near for near in _neighbours(cell, size) if near not in owner]
    return owner


def _join(rng: random.Random, size: int, owner: dict[Cell, int], areas: int,
          stars: int) -> dict[Cell, int] | None:
    """Merge the areas, ``stars`` at a time, into connected regions. Choosing
    which go together is itself an exact cover problem."""
    touch: list[set] = [set() for _ in range(areas)]
    for cell, i in owner.items():
        for near in _neighbours(cell, size):
            if owner[near] != i:
                touch[i].add(owner[near])
    groups: list[tuple] = [(i,) for i in range(areas)]
    for _ in range(stars - 1):
        bigger = {tuple(sorted((*g, j))) for g in groups for i in g for j in touch[i] if j not in g}
        groups = sorted(bigger)
    cover = ExactCover(groups, {i: 1 for i in range(areas)})
    try:
        chosen = next(cover.solutions(1, SearchStats(max_nodes=20_000), rng), None)
    except SearchBudgetExceeded:
        return None
    if chosen is None:
        return None
    region = {i: number for number, row in enumerate(chosen) for i in groups[row]}
    return {cell: region[i] for cell, i in owner.items()}


def _widen(rng: random.Random, size: int, owner: dict[Cell, int], answer: set) -> bool:
    """Give each one-square region a second square: a region of one is a star
    handed to the solver. False if some region has nowhere to grow."""
    count = Counter(owner.values())
    for cell, region in list(owner.items()):
        if count[region] > 1:
            continue
        choices = []
        for near in _neighbours(cell, size):
            donor = owner[near]
            rest = {c for c, r in owner.items() if r == donor and c != near}
            if near not in answer and len(rest) > 1 and _connected(rest):
                choices.append(near)
        if not choices:
            return False
        near = rng.choice(choices)
        count[owner[near]] -= 1
        count[region] += 1
        owner[near] = region
    return True


def _puzzle(size: int, owner: dict[Cell, int], stars: int) -> StarBattle:
    """Regions named A, B, C ... in the order they are first met."""
    names: dict[int, str] = {}
    grid = [[names.setdefault(owner[x, y], _label(len(names))) for x in range(size)]
            for y in range(size)]
    return StarBattle(grid, stars)


def generate(rng: random.Random, size: int, stars: int = 1, max_tries: int = 2000,
             max_moves: int | None = None, max_nodes: int | None = 100_000) -> StarBattle:
    """A ``size`` x ``size`` puzzle with exactly one solution.

    Stars are placed first and regions grown around them. While a second
    solution exists, one of its squares is moved into a neighbouring region,
    which rules that solution out and leaves the intended one alone. With one
    star, no region is a single square (above 1x1): that would give a star away.
    """
    if stars < 1 or size < 1:
        raise ValueError("size and stars must be 1 or more")
    nowhere = f"no way to place {stars} stars in every row of a {size}x{size} grid"
    if ((size + 1) // 2) ** 2 < size * stars:       # one star to a 2 x 2 block
        raise ValueError(nowhere)
    moves = max_moves if max_moves is not None else size * size
    # Large grids with regions of like size nearly all have many solutions, so
    # there the sizes are made to differ. It makes the puzzles a little easier.
    if stars == 1:
        uneven = 4 if size > 12 else 2 if size == 12 else 0
    else:
        uneven = 4 if size > 10 else 0
    for _ in range(max_tries):
        try:
            placed = next(_matrix(size, size, stars, []).solutions(
                1, SearchStats(max_nodes=1_000_000), rng), None)
        except SearchBudgetExceeded:
            continue
        if placed is None:
            raise ValueError(nowhere)
        answer = [(r % size, r // size) for r in placed]
        owner = _grow(rng, size, answer, uneven)
        owner = _join(rng, size, owner, len(answer), stars)
        if owner is None:
            continue
        intended = set(answer)
        smallest = 2 if stars == 1 and size > 1 else 1
        if smallest > 1 and not _widen(rng, size, owner, intended):
            continue
        for _ in range(moves):
            puzzle = _puzzle(size, owner, stars)
            try:
                found = list(puzzle.solutions(2, SearchStats(max_nodes=max_nodes)))
            except SearchBudgetExceeded:
                break
            other = next((s for s in found if set(s) != intended), None)
            if other is None:
                return puzzle
            choices = []
            for cell in other:
                if cell in intended:
                    continue
                here = owner[cell]
                rest = {c for c, r in owner.items() if r == here and c != cell}
                there = sorted({owner[n] for n in _neighbours(cell, size)} - {here})
                if there and len(rest) >= smallest and _connected(rest):
                    choices += [(cell, r) for r in there]
            if not choices:
                break
            cell, region = rng.choice(choices)
            owner[cell] = region
    raise RuntimeError("no puzzle found; try another seed or raise max_tries")

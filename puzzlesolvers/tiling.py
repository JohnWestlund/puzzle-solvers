"""Polyomino tiling: cover a board exactly with a bag of pieces.

This replaces ``tangram.py``. The board is any set of cells (holes allowed);
each piece has a shape and a count. Pieces may be translated and, if asked,
rotated and/or mirrored. The puzzle is an exact cover problem:

* one primary column per board cell (covered exactly once)
* one column per piece type, covered ``count`` times (primary when every piece
  must be used, secondary when the bag is "use at most")

Solutions are lists of ``(piece name, frozenset of cells)``.
"""

from __future__ import annotations

import random
import re
from collections import Counter
from dataclasses import dataclass
from typing import Iterable, Iterator, Sequence

from . import deduce, gridfmt
from .cnf import CNF
from .core import Rating, SearchBudgetExceeded, SearchStats, is_cell
from .exact_cover import ExactCover

Cell = tuple[int, int]
Shape = frozenset  # of (x, y)


def normalize(cells: Iterable[Cell]) -> Shape:
    cells = list(cells)
    x0 = min(x for x, _ in cells)
    y0 = min(y for _, y in cells)
    return frozenset((x - x0, y - y0) for x, y in cells)


def orientations(cells: Iterable[Cell], rotate: bool = False,
                 reflect: bool = False) -> list[Shape]:
    """Distinct normalized orientations of a shape, in a stable order."""
    base = normalize(cells)
    variants = [base]
    if rotate:
        cur = base
        for _ in range(3):
            cur = normalize((-y, x) for x, y in cur)
            variants.append(cur)
    if reflect:
        variants += [normalize((-x, y) for x, y in v) for v in list(variants)]
    seen: dict = {}
    for v in variants:
        seen.setdefault(v, None)
    return list(seen)


def canonical(cells: Iterable[Cell], rotate: bool = False,
              reflect: bool = False) -> Shape:
    """One representative per equivalence class of shapes."""
    return min(orientations(cells, rotate, reflect), key=lambda s: sorted(s))


def _free(shapes: dict[str, str]) -> dict[str, Shape]:
    return {name: normalize(gridfmt.cells_of(gridfmt.parse(text)))
            for name, text in shapes.items()}


#: The five free tetrominoes (use with rotate=True; add reflect=True for S/Z, J/L).
TETROMINOES = _free({"I": "4", "O": "2.2", "T": "3.-1,1", "S": "-1,2.2", "L": "1.1.2"})
#: The twelve free pentominoes.
PENTOMINOES = _free({
    "F": "-1,2.2.-1,1", "I": "5", "L": "1.1.1.2", "N": "-1,1.2.1.1", "P": "2.2.1",
    "T": "3.-1,1.-1,1", "U": "1,-1,1.3", "V": "1.1.3", "W": "1.2.-1,2",
    "X": "-1,1.3.-1,1", "Y": "-1,1.2.-1,1.-1,1", "Z": "2.-1,1.-1,2",
})


@dataclass(frozen=True)
class Piece:
    name: str
    cells: Shape
    count: int = 1

    @classmethod
    def from_text(cls, name: str, text: str, count: int = 1) -> "Piece":
        return cls(name, normalize(gridfmt.cells_of(gridfmt.parse(text))), count)


def squares(text: str, what: str) -> set:
    """The open cells of a board or piece given as text.

    Anything that is not a number is refused, not quietly read as a wall.
    ``what`` names it in the message ("The board", "Piece 2").
    """
    if not isinstance(text, str) or not text.replace("\\", "").strip():
        raise ValueError(f"{what} is empty.")
    if re.search(r"\\(?![-\\])", text):            # it would join the digits around it
        raise ValueError(f"{what}: a backslash only goes before a '-'.")
    try:
        rows = gridfmt.parse(text)
    except ValueError as error:
        if "too many" in str(error):
            raise ValueError(f"{what} is too large.") from None
        rows = []                                       # only separators
    for row in rows:
        for cell in row:
            if cell is not gridfmt.OPEN and cell is not gridfmt.WALL:
                shown = cell if len(cell) <= 8 else cell[:8] + "..."
                raise ValueError(f"{what}: {shown!r} is not a number.")
    cells = gridfmt.cells_of(rows, keep=lambda c: c is gridfmt.OPEN)
    if not cells:
        raise ValueError(f"{what} has no squares{' to cover' if what == 'The board' else ''}.")
    return cells


class Tiling:
    """A board and a bag of pieces.

    use_all  True: every piece in the bag is placed and the board is covered
             exactly. False: the board is covered exactly using at most
             ``count`` of each piece.
    """

    def __init__(self, board: Iterable[Cell], pieces: Sequence[Piece],
                 rotate: bool = False, reflect: bool = False,
                 use_all: bool = True):
        self.board = frozenset(board)
        if not self.board:
            raise ValueError("empty board")
        names = [p.name for p in pieces]
        if len(set(names)) != len(names):
            raise ValueError("piece names must be unique")
        self.pieces = list(pieces)
        self.rotate, self.reflect, self.use_all = rotate, reflect, use_all
        self._placements = self._all_placements()

    # ---- text -----------------------------------------------------------
    @classmethod
    def from_text(cls, board: str, pieces: Sequence[str], **kw) -> "Tiling":
        """Board and pieces in grid text; open cells are cells to cover.

        Identical pieces are merged into one piece with a count. Pieces are
        named a, b, c ... in the order given.
        """
        cells = squares(board, "The board")
        rotate, reflect = kw.get("rotate", False), kw.get("reflect", False)
        bag: dict[Shape, list] = {}
        for i, text in enumerate(pieces):
            shape = normalize(squares(text, f"Piece {i + 1}"))
            key = canonical(shape, rotate, reflect)
            if key in bag:
                bag[key][2] += 1
            else:
                bag[key] = [_letter(i), shape, 1]
        return cls(cells, [Piece(n, s, c) for n, s, c in bag.values()], **kw)

    def to_text(self) -> tuple[str, list[str]]:
        texts = []
        for p in self.pieces:
            texts += [gridfmt.shape_text(p.cells)] * p.count
        return gridfmt.shape_text(self.board), texts

    # ---- model ----------------------------------------------------------
    def _all_placements(self) -> list[tuple[int, Shape]]:
        out = []
        board = self.board
        for i, piece in enumerate(self.pieces):
            if len(piece.cells) > len(board):
                continue             # fits nowhere, and a huge one takes for ever to try
            for shape in orientations(piece.cells, self.rotate, self.reflect):
                ax, ay = min(shape)          # anchor: put it on every board cell
                for bx, by in sorted(board):
                    dx, dy = bx - ax, by - ay
                    placed = frozenset((x + dx, y + dy) for x, y in shape)
                    if placed <= board:
                        out.append((i, placed))
        return list(dict.fromkeys(out))

    def fits(self) -> dict[str, int]:
        """How many placements each piece has on the empty board."""
        c = Counter(self.pieces[i].name for i, _ in self._placements)
        return {p.name: c[p.name] for p in self.pieces}

    def _matrix(self) -> ExactCover:
        rows = [tuple(cells) + (("piece", i),) for i, cells in self._placements]
        cells = {c: 1 for c in sorted(self.board)}
        bag = {("piece", i): p.count for i, p in enumerate(self.pieces)}
        if self.use_all:
            return ExactCover(rows, primary={**cells, **bag})
        return ExactCover(rows, primary=cells, secondary=bag)

    # ---- clauses and deduction --------------------------------------------
    def placement_list(self) -> list[tuple[int, Shape]]:
        """Every (piece index, cells) that fits: variable v is item v - 1."""
        return self._placements

    def _groups(self):
        """(variables, fewest, most) for each cell, then for each piece."""
        by_cell: dict = {c: [] for c in sorted(self.board)}
        by_piece: list[list[int]] = [[] for _ in self.pieces]
        for v, (i, cells) in enumerate(self._placements, 1):
            by_piece[i].append(v)
            for c in cells:
                by_cell[c].append(v)
        groups = [(vs, 1, 1) for vs in by_cell.values()]
        groups += [(vs, p.count if self.use_all else 0, p.count)
                   for vs, p in zip(by_piece, self.pieces)]
        return groups

    def cnf(self) -> tuple[list[list[int]], int]:
        """The puzzle as clauses; variables 1..len(placement_list()) are the
        placements, any further ones are counters. Returns (clauses, total)."""
        formula = CNF(len(self._placements))
        if not self._area_ok():
            formula.clauses.append([])
        for variables, low, high in self._groups():
            formula.count(variables, low, high)
        return formula.clauses, formula.n_vars

    def placement_vars(self, solution) -> list[int]:
        """The variables of the placements a solution uses."""
        index = {(self.pieces[i].name, cells): v
                 for v, (i, cells) in enumerate(self._placements, 1)}
        return sorted(index[name, frozenset(cells)] for name, cells in solution)

    def logic_model(self) -> deduce.Model:
        groups = [(vs, range(low, high + 1)) for vs, low, high in self._groups()]
        if not self._area_ok():
            groups.append(([], (1,)))           # nothing can satisfy this
        return deduce.Model(len(self._placements), groups)

    def _area_ok(self) -> bool:
        area = sum(len(p.cells) * p.count for p in self.pieces)
        return area == len(self.board) if self.use_all else area >= len(self.board)

    # ---- solving --------------------------------------------------------
    def solutions(self, limit: int | None = None, stats: SearchStats | None = None,
                  rng: random.Random | None = None) -> Iterator[list[tuple[str, Shape]]]:
        stats = stats if stats is not None else SearchStats()
        if not self._area_ok():
            stats.visit(0)
            return
        for rows in self._matrix().solutions(limit, stats, rng):
            yield [(self.pieces[self._placements[r][0]].name, self._placements[r][1])
                   for r in rows]

    def solve(self, rng: random.Random | None = None):
        return next(self.solutions(limit=1, rng=rng), None)

    def count(self, limit: int | None = 2) -> int:
        return sum(1 for _ in self.solutions(limit))

    def rate(self) -> Rating:
        stats = SearchStats()
        for _ in self.solutions(limit=2, stats=stats):
            pass
        return Rating.from_stats(stats, size=len(self.board))

    def check(self, solution) -> list[str]:
        """Problems with a proposed solution ([] means it is valid)."""
        problems = []
        by_name = {p.name: p for p in self.pieces}
        used: Counter = Counter()
        covered: Counter = Counter()
        for entry in solution:
            if not (isinstance(entry, (tuple, list)) and len(entry) == 2
                    and isinstance(entry[0], str)
                    and isinstance(entry[1], (tuple, list, set, frozenset)) and entry[1]
                    and all(map(is_cell, entry[1]))):
                problems.append("a placement is not (piece name, cells)")
                continue
            name, cells = entry[0], [tuple(c) for c in entry[1]]
            if len(set(cells)) != len(cells):
                problems.append(f"piece {name!r} lists a cell twice")
            piece = by_name.get(name)
            if piece is None:
                problems.append(f"unknown piece {name!r}")
                continue
            used[name] += 1
            if normalize(cells) not in orientations(piece.cells, self.rotate, self.reflect):
                problems.append(f"piece {name!r} placed in a shape it cannot take")
            covered.update(cells)
        for name, n in used.items():
            if name in by_name and n > by_name[name].count:
                problems.append(f"piece {name!r} used {n} times, bag has {by_name[name].count}")
        if self.use_all:
            for p in self.pieces:
                if used[p.name] < p.count:
                    problems.append(f"piece {p.name!r} used {used[p.name]} of {p.count}")
        off = set(covered) - self.board
        if off:
            problems.append(f"{len(off)} cells off the board")
        twice = [c for c, n in covered.items() if n > 1]
        if twice:
            problems.append(f"{len(twice)} cells covered more than once")
        missing = self.board - set(covered)
        if missing:
            problems.append(f"{len(missing)} board cells uncovered")
        return problems

    def render(self, solution, color: bool = False) -> str:
        return render_cells(self.board, solution, color)


def _letter(i: int) -> str:
    import string
    letters = string.ascii_letters
    return letters[i] if i < len(letters) else f"p{i}"


_COLORS = ["\033[41m", "\033[42m", "\033[43m", "\033[44m", "\033[45m", "\033[46m",
           "\033[101m", "\033[102m", "\033[103m", "\033[104m", "\033[105m", "\033[106m"]


def render_cells(board, solution, color: bool = False) -> str:
    """Draw a tiling: each placed piece gets its own letter (A, B, ...) and a
    legend line says which bag piece each letter is."""
    owner = {}
    legend = []
    for k, (name, cells) in enumerate(solution or []):
        mark = _mark(k)
        legend.append(f"{mark}={name}")
        for c in cells:
            owner[c] = (k, mark)
    xs = [x for x, _ in board] + [x for x, _ in owner]
    ys = [y for _, y in board] + [y for _, y in owner]
    lines = []
    for y in range(min(ys), max(ys) + 1):
        out = []
        for x in range(min(xs), max(xs) + 1):
            if (x, y) in owner:
                k, ch = owner[(x, y)]
                out.append(f"{_COLORS[k % len(_COLORS)]}{ch}\033[0m" if color else ch)
            else:
                out.append("_" if (x, y) in board else " ")
        lines.append(" ".join(out).rstrip())
    if legend:
        lines.append("(" + " ".join(legend) + ")")
    return "\n".join(lines)


def _mark(k: int) -> str:
    import string
    marks = string.ascii_uppercase + string.ascii_lowercase + string.digits
    return marks[k % len(marks)]


def generate(rng: random.Random, width: int, height: int,
             shapes: dict[str, Shape] | None = None, holes: int = 0,
             rotate: bool = True, reflect: bool = False, unique: bool = False,
             max_tries: int = 200, max_nodes: int | None = 200_000) -> Tiling:
    """A random solvable tiling puzzle on a width x height board.

    Holes are punched at random, the board is tiled at random with the given
    shapes (tetrominoes by default), and the pieces used become the bag. With
    ``unique=True`` only puzzles with exactly one solution are returned
    (holes help: a plain rectangle is symmetric, so it rarely has one).
    """
    shapes = shapes or TETROMINOES
    for _ in range(max_tries):
        cells = [(x, y) for y in range(height) for x in range(width)]
        board = set(cells) - set(rng.sample(cells, holes))
        # Unlimited copies of every shape; cover the board, use what fits.
        free = Tiling(board, [Piece(n, s, count=len(board)) for n, s in shapes.items()],
                      rotate=rotate, reflect=reflect, use_all=False)
        answer = free.solve(rng=rng)
        if answer is None:
            continue
        bag = Counter(name for name, _ in answer)
        pieces = [Piece(n, shapes[n], bag[n]) for n in sorted(bag)]
        puzzle = Tiling(board, pieces, rotate=rotate, reflect=reflect)
        if unique:
            try:
                n = sum(1 for _ in puzzle.solutions(2, SearchStats(max_nodes=max_nodes)))
            except SearchBudgetExceeded:
                continue
            if n != 1:
                continue
        return puzzle
    raise RuntimeError("no puzzle found; loosen the constraints or raise max_tries")

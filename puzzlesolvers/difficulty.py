"""How hard a puzzle is, for ordering level packs.

``score`` is log2(1 + conflicts) of a SAT solver that finds the solution and
proves it is the only one, averaged over the eight ways of turning and
mirroring the puzzle. Turning a puzzle does not change how hard it is, but it
changes which choices a solver happens to make first; averaging takes most of
that luck out, and makes the score the same for all eight versions.

Why not ``rate()``: it measures the plain search, which at 12x12 and above
depends more on luck than on the puzzle and often does not finish
(``tools/rating_study.py`` has the figures). No measure here has been compared
with how long people take, so treat the order as an estimate.

``lookahead`` reports what a person's methods achieve without guessing:
rounds of look-ahead, and how many variables are still open when those stop
helping (0 means the puzzle yields to them completely).

Needs python-sat, or ``engine="builtin"``.
"""

from __future__ import annotations

import math

from . import deduce, numberlink_sat
from .core import SearchStats
from .numberlink import Numberlink
from .starbattle import StarBattle
from .tiling import Piece, Tiling, canonical


def _turn(cell, k: int):
    """Symmetry number k (0-7) of the square, about the origin."""
    x, y = cell
    if k & 1:
        x = -x
    if k & 2:
        y = -y
    return (y, x) if k & 4 else (x, y)


def orientation(puzzle, k: int):
    """The puzzle turned, with endpoints, pieces or regions renamed in a fixed
    order and each piece drawn a fixed way up, so that the result does not depend
    on how the original named, listed or drew them."""
    if isinstance(puzzle, Numberlink):
        cells = [(x, y) for y in range(puzzle.height) for x in range(puzzle.width)]
        x0 = min(_turn(c, k)[0] for c in cells)
        y0 = min(_turn(c, k)[1] for c in cells)

        def move(c):
            x, y = _turn(c, k)
            return x - x0, y - y0

        width, height = (puzzle.height, puzzle.width) if k & 4 else (puzzle.width, puzzle.height)
        ends = sorted((sorted(map(move, pair), key=lambda c: (c[1], c[0]))
                       for pair in puzzle.pairs.values()), key=lambda p: (p[0][1], p[0][0]))
        return Numberlink(width, height, {f"P{i}": tuple(p) for i, p in enumerate(ends)},
                          {move(c) for c in puzzle.walls}, puzzle.fill)
    if isinstance(puzzle, Tiling):
        board = [_turn(c, k) for c in puzzle.board]
        x0, y0 = min(x for x, _ in board), min(y for _, y in board)
        shapes = []
        for piece in puzzle.pieces:
            cells = [_turn(c, k) for c in piece.cells]
            shape = canonical(cells, puzzle.rotate, puzzle.reflect)
            shapes.append((sorted(shape), piece.count))
        shapes.sort()
        return Tiling({(x - x0, y - y0) for x, y in board},
                      [Piece(f"p{i}", frozenset(s), n) for i, (s, n) in enumerate(shapes)],
                      rotate=puzzle.rotate, reflect=puzzle.reflect, use_all=puzzle.use_all)
    if isinstance(puzzle, StarBattle):
        turned = {_turn((x, y), k): label for y, row in enumerate(puzzle.grid)
                  for x, label in enumerate(row)}
        x0, y0 = min(x for x, _ in turned), min(y for _, y in turned)
        width, height = (puzzle.height, puzzle.width) if k & 4 else (puzzle.width, puzzle.height)
        names: dict = {}
        return StarBattle([[f"r{names.setdefault(turned[x + x0, y + y0], len(names))}"
                            for x in range(width)] for y in range(height)], puzzle.stars)
    raise TypeError(f"cannot rate {type(puzzle).__name__}")


def conflicts(puzzle, engine: str | None = None) -> int:
    """SAT conflicts spent finding up to two solutions."""
    if isinstance(puzzle, Numberlink):
        stats = SearchStats()
        for _ in numberlink_sat.solutions(puzzle, 2, stats, shortcut=False, engine=engine):
            pass
        return stats.guesses
    clauses, _ = puzzle.cnf()
    if any(not c for c in clauses):
        return 0
    n = len(puzzle.placement_list())
    with numberlink_sat.solver(clauses, engine) as sat:
        if sat.solve():
            sat.add_clause([-v for v in sat.get_model() if 0 < v <= n])
            sat.solve()
        return (sat.accum_stats() or {}).get("conflicts", 0)


def rate(puzzle, engine: str | None = None, lookahead: bool = True) -> dict:
    """``{"score", "conflicts", "lookahead": {"rounds", "undecided"}}``.

    ``score`` and ``conflicts`` (the plain mean) are over the eight
    orientations; the look-ahead figures do not depend on orientation.

    Conflicts are counted by python-sat. ``engine="builtin"`` counts them with
    :mod:`puzzlesolvers.cdcl` instead, which needs nothing installed and gives
    somewhat different numbers. ``lookahead=False`` leaves that part out, which
    saves much time on large tiling boards; the score is the same.
    """
    if engine != "builtin" and not numberlink_sat.available():
        raise ImportError("rating needs python-sat: pip install python-sat")
    spent = [conflicts(orientation(puzzle, k), engine) for k in range(8)]
    rating = {
        "score": round(sum(math.log2(1 + c) for c in spent) / 8, 3),
        "conflicts": round(sum(spent) / 8, 1),
    }
    if lookahead:
        look = deduce.solve(puzzle.logic_model(), limit=2, branch=False)
        rating["lookahead"] = {"rounds": look.rounds, "undecided": look.undecided}
    return rating


def words(score: float) -> str:
    """A rough word for a score. The bands are round numbers, not calibrated
    against people, and not comparable between puzzle types."""
    for limit, word in ((1, "very easy"), (4, "easy"), (7, "medium"), (10, "hard")):
        if score < limit:
            return word
    return "very hard"


def order(rating: dict) -> tuple:
    """Sort key, easiest first. Look-ahead settles ties between puzzles the
    SAT solver finds equally easy (often: no conflicts at all)."""
    look = rating["lookahead"]
    return rating["score"], look["undecided"], look["rounds"]

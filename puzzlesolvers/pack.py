"""Level packs: unique puzzles, easiest first, each with a proof.

A pack is JSON::

    {"format": "puzzle-solvers level pack", "version": 1,
     "type": "numberlink", "tiling" or "starbattle", "seed": 1, "sizes": ["8x8"], "count": 5,
     "levels": [{"level": 1, "size": "8x8", "puzzle": ..., "rating": ...,
                 "solution": ..., "proof": ...}, ...]}

``puzzle`` is ``{"grid": text}`` for Numberlink, ``{"board", "pieces",
"rotate", "reflect"}`` for tiling and ``{"grid": text, "stars": n}`` for Star
Battle, in the grid text format. ``solution`` is ``{label: [[x, y], ...]}``,
``[[piece name, [[x, y], ...]], ...]`` (pieces named a, b, c ... in the order
listed) or ``[[x, y], ...]``, the stars. ``rating`` is described in
:mod:`puzzlesolvers.difficulty` and ``proof`` in :mod:`puzzlesolvers.certify`.

The same arguments give the same bytes (with the same python-sat version).
Without python-sat the pack is built with the built-in solver: the same kind of
pack, slower, with its own ratings (so possibly its own order) and longer
proofs. Its header then says ``"engine": "builtin"``.
Level number i of a size is drawn from its own seed, so raising ``count`` adds
puzzles without changing the ones already there.

Neither building nor :func:`verify` needs anything beyond the standard library.
"""

from __future__ import annotations

import json
import random
from typing import Callable, Sequence

from . import certify, difficulty, numberlink, numberlink_sat, starbattle, tiling
from .core import is_cell
from .numberlink import Numberlink
from .starbattle import StarBattle
from .tiling import PENTOMINOES, TETROMINOES, Tiling

FORMAT = "puzzle-solvers level pack"
VERSION = 1
TYPES = ("numberlink", "tiling", "starbattle")


def load_puzzle(kind: str, spec: dict):
    """The puzzle object a level's ``puzzle`` entry describes."""
    if kind == "numberlink":
        return Numberlink.from_text(spec["grid"])
    if kind == "tiling":
        return Tiling.from_text(spec["board"], spec["pieces"], rotate=spec["rotate"],
                                reflect=spec["reflect"])
    if kind == "starbattle":
        return StarBattle.from_text(spec["grid"], spec["stars"])
    raise ValueError(f"unknown puzzle type {kind!r}")


def load_solution(kind: str, data):
    """A level's ``solution`` entry in the form the puzzle's methods use.
    Anything but whole-number cells raises ValueError."""
    def cells(items):
        if not isinstance(items, list) or not all(map(is_cell, items)):
            raise ValueError("a solution cell is not a pair of whole numbers")
        return [tuple(c) for c in items]

    if kind == "numberlink":
        if not isinstance(data, dict):
            raise ValueError("the solution is not a mapping from labels to paths")
        return {label: cells(path) for label, path in data.items()}
    if kind == "starbattle":
        return cells(data)
    if not isinstance(data, list):
        raise ValueError("the solution is not a list of placements")
    out = []
    for name, placed in data:
        placed = cells(placed)
        if len(set(placed)) != len(placed):
            raise ValueError("a placement lists a cell twice")
        out.append((name, frozenset(placed)))
    return out


def _dump_solution(kind: str, solution):
    if kind == "numberlink":
        return {label: [list(c) for c in path] for label, path in solution.items()}
    if kind == "starbattle":
        return sorted(list(c) for c in solution)
    return sorted([name, sorted(list(c) for c in cells)] for name, cells in solution)


def _make_numberlink(rng, width: int, height: int, pairs: int | None) -> dict:
    n = round((width + height) / 2) if pairs is None else pairs
    return {"grid": numberlink.generate(rng, width, height, n).to_text()}


def _make_tiling(rng, width: int, height: int, holes: int | None, pentominoes: bool) -> dict:
    shapes = PENTOMINOES if pentominoes else TETROMINOES
    size = 5 if pentominoes else 4
    area = width * height
    if holes is None:
        # about one cell in seven, leaving a multiple of the piece size; if
        # that gives nothing unique, try one piece more or fewer
        base = area - size * round(area * 0.85 / size)
        choices = [h for h in (base, base + size, base - size) if 0 <= h < area]
    else:
        choices = [holes]
    failure = None
    for h in choices:
        try:
            puzzle = tiling.generate(rng, width, height, shapes=shapes, holes=h,
                                     rotate=True, unique=True)
        except RuntimeError as error:
            failure = error
            continue
        board, pieces = puzzle.to_text()
        return {"board": board, "pieces": pieces, "rotate": True, "reflect": False}
    raise RuntimeError(f"{width}x{height}: {failure or 'no hole count fits the pieces'}")


def _make_starbattle(rng, size: int, stars: int) -> dict:
    return {"grid": starbattle.generate(rng, size, stars).to_text(), "stars": stars}


def _identity(puzzle) -> str:
    """What makes two levels the same puzzle: not their letters, the order of
    their pieces or how the file happens to write them."""
    plain = difficulty.orientation(puzzle, 0)
    if isinstance(plain, Numberlink):
        return repr((plain.to_text(), plain.fill))
    if isinstance(plain, StarBattle):
        return repr((plain.to_text(), plain.stars))
    return repr((plain.to_text(), plain.rotate, plain.reflect, plain.use_all))


def build(kind: str, sizes: Sequence[tuple[int, int]], count: int, seed: int,
          pairs: int | None = None, holes: int | None = None, pentominoes: bool = False,
          progress: Callable[[str], None] | None = None, stars: int | None = None) -> dict:
    """A pack of ``count`` puzzles of each size, ordered easiest to hardest."""
    if kind not in TYPES:
        raise ValueError(f"type must be one of {TYPES}")
    if count < 1 or not sizes:
        raise ValueError("need at least one size and a count of 1 or more")
    if stars is not None and kind != "starbattle":
        raise ValueError("stars apply to starbattle only")
    if kind == "starbattle":
        if pairs is not None or holes is not None or pentominoes:
            raise ValueError("pairs, holes and pentominoes do not apply to starbattle")
        if any(w != h for w, h in sizes):
            raise ValueError("starbattle grids are square")
        stars = 1 if stars is None else stars
        if stars < 1:
            raise ValueError("need at least one star")
    elif kind == "numberlink":
        if holes is not None or pentominoes:
            raise ValueError("holes and pentominoes apply to tiling only")
        if pairs is not None and pairs < 1:
            raise ValueError("need at least one pair")
    else:
        if pairs is not None:
            raise ValueError("pairs apply to numberlink only")
        if holes is not None and not all(0 <= holes < w * h for w, h in sizes):
            raise ValueError("holes must be 0 or more and fewer than the squares of the board")
    engine = None if numberlink_sat.available() else "builtin"
    levels, seen = [], set()
    for width, height in dict.fromkeys(sizes):
        made = attempt = failed = 0
        while made < count:
            if attempt >= 5 * count + 20:
                raise RuntimeError(f"{width}x{height}: only {made} different puzzles found")
            rng = random.Random(f"{seed}:{kind}:{width}x{height}:{attempt}")
            attempt += 1
            try:
                if kind == "numberlink":
                    spec = _make_numberlink(rng, width, height, pairs)
                elif kind == "starbattle":
                    spec = _make_starbattle(rng, width, stars)
                else:
                    spec = _make_tiling(rng, width, height, holes, pentominoes)
            except RuntimeError as error:
                failed += 1             # one unlucky seed; three in a row is the request
                if failed >= 3:
                    raise RuntimeError(str(error) if kind == "tiling" else f"{width}x{height}: {error}") from None
                continue
            failed = 0
            # Everything below is about the puzzle as a reader will rebuild it.
            puzzle = load_puzzle(kind, spec)
            key = _identity(puzzle)
            if key in seen:
                continue
            seen.add(key)
            # without python-sat the default backend is the plain search, which
            # can take many minutes on one large grid
            solution = next(puzzle.solutions(1, backend="builtin")
                            if engine and kind == "numberlink" else puzzle.solutions(1))
            levels.append({
                "level": 0,
                "size": f"{width}x{height}",
                "puzzle": spec,
                "rating": difficulty.rate(puzzle, engine),
                "solution": _dump_solution(kind, solution),
                "proof": certify.prove(puzzle, solution),
            })
            made += 1
            if progress:
                progress(f"{width}x{height}: {made}/{count}")
    levels.sort(key=_order)
    for number, level in enumerate(levels, 1):
        level["level"] = number
    return {"format": FORMAT, "version": VERSION, "type": kind, "seed": seed,
            "sizes": [f"{w}x{h}" for w, h in dict.fromkeys(sizes)], "count": count,
            **({"engine": engine} if engine else {}), "levels": levels}


def _order(level: dict) -> tuple:
    width, height = map(int, level["size"].split("x"))
    return (difficulty.order(level["rating"]), width * height,
            json.dumps(level["puzzle"], sort_keys=True))


def dumps(pack: dict) -> str:
    """The pack as text, one level per line."""
    compact = lambda value: json.dumps(value, separators=(",", ":"))  # noqa: E731
    head = "".join(f"{compact(k)}:{compact(v)},\n" for k, v in pack.items() if k != "levels")
    levels = ",\n".join(compact(level) for level in pack["levels"])
    return "{\n" + head + '"levels":[\n' + levels + "\n]}\n"


def _fits(puzzle, size: str) -> bool:
    """Whether a puzzle is the size its level says."""
    width, height = map(int, size.split("x"))
    if isinstance(puzzle, (Numberlink, StarBattle)):
        return (puzzle.width, puzzle.height) == (width, height)
    xs, ys = zip(*puzzle.board)         # holes may trim the board's outline
    return max(xs) - min(xs) < width and max(ys) - min(ys) < height


def verify(pack: dict) -> list[str]:
    """Problems with a pack ([] if it holds the levels it says it does, each
    valid, provably unique, different from the others and in order). Ratings
    are read, not recomputed. Needs only the standard library."""
    problems = []
    unreadable = (ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError,
                  MemoryError)
    try:
        if pack["format"] != FORMAT or pack["version"] != VERSION:
            return ["not a level pack this version understands"]
        kind, levels = pack["type"], pack["levels"]
        if kind not in TYPES:
            return [f"unknown puzzle type {kind!r}"]
        sizes, count = pack["sizes"], pack["count"]
        if not isinstance(levels, list) or not levels:
            return ["the pack has no levels"]
        if sorted(level["size"] for level in levels) != sorted(sizes * count):
            problems.append(f"the pack does not hold {count} levels of each of {sizes}")
        seen = set()
        for number, level in enumerate(levels, 1):
            if level["level"] != number:
                problems.append(f"level {number}: numbered {level['level']}")
            try:
                puzzle = load_puzzle(kind, level["puzzle"])
                key = _identity(puzzle)
                if key in seen:
                    problems.append(f"level {number}: the same puzzle as an earlier level")
                seen.add(key)
                if not _fits(puzzle, level["size"]):
                    problems.append(f"level {number}: the puzzle is not {level['size']}")
                solution = load_solution(kind, level["solution"])
                found = certify.verify(puzzle, solution, level["proof"])
            except unreadable as error:
                found = [f"unreadable: {error!r}"]
            problems += [f"level {number}: {p}" for p in found]
        if [_order(level) for level in levels] != sorted(_order(level) for level in levels):
            problems.append("levels are not ordered easiest first")
    except unreadable as error:
        problems.append(f"malformed pack: {error!r}")
    return problems

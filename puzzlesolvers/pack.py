"""Level packs: unique puzzles, easiest first, each with a proof.

A pack is JSON::

    {"format": "puzzle-solvers level pack", "version": 1,
     "type": "numberlink" or "tiling", "seed": 1, "sizes": ["8x8"], "count": 5,
     "levels": [{"level": 1, "size": "8x8", "puzzle": ..., "rating": ...,
                 "solution": ..., "proof": ...}, ...]}

``puzzle`` is ``{"grid": text}`` for Numberlink and ``{"board", "pieces",
"rotate", "reflect"}`` for tiling, in the grid text format. ``solution`` is
``{label: [[x, y], ...]}`` or ``[[piece name, [[x, y], ...]], ...]``, with
pieces named a, b, c ... in the order listed. ``rating`` is described in
:mod:`puzzlesolvers.difficulty` and ``proof`` in :mod:`puzzlesolvers.certify`.

The same arguments give the same bytes (with the same python-sat version).
Level number i of a size is drawn from its own seed, so raising ``count`` adds
puzzles without changing the ones already there.

Building needs python-sat; :func:`verify` does not.
"""

from __future__ import annotations

import json
import random
from typing import Callable, Sequence

from . import certify, difficulty, numberlink, tiling
from .numberlink import Numberlink
from .tiling import PENTOMINOES, TETROMINOES, Tiling

FORMAT = "puzzle-solvers level pack"
VERSION = 1
TYPES = ("numberlink", "tiling")


def load_puzzle(kind: str, spec: dict):
    """The puzzle object a level's ``puzzle`` entry describes."""
    if kind == "numberlink":
        return Numberlink.from_text(spec["grid"])
    if kind == "tiling":
        return Tiling.from_text(spec["board"], spec["pieces"], rotate=spec["rotate"],
                                reflect=spec["reflect"])
    raise ValueError(f"unknown puzzle type {kind!r}")


def load_solution(kind: str, data):
    """A level's ``solution`` entry in the form the puzzle's methods use."""
    if kind == "numberlink":
        return {label: [tuple(c) for c in path] for label, path in data.items()}
    return [(name, frozenset(map(tuple, cells))) for name, cells in data]


def _dump_solution(kind: str, solution):
    if kind == "numberlink":
        return {label: [list(c) for c in path] for label, path in solution.items()}
    return sorted([name, sorted(list(c) for c in cells)] for name, cells in solution)


def _make_numberlink(rng, width: int, height: int, pairs: int | None) -> dict:
    n = pairs or round((width + height) / 2)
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


def build(kind: str, sizes: Sequence[tuple[int, int]], count: int, seed: int,
          pairs: int | None = None, holes: int | None = None, pentominoes: bool = False,
          progress: Callable[[str], None] | None = None) -> dict:
    """A pack of ``count`` puzzles of each size, ordered easiest to hardest."""
    if kind not in TYPES:
        raise ValueError(f"type must be one of {TYPES}")
    if count < 1 or not sizes:
        raise ValueError("need at least one size and a count of 1 or more")
    levels, seen = [], set()
    for width, height in dict.fromkeys(sizes):
        made = attempt = 0
        while made < count:
            if attempt >= 5 * count + 20:
                raise RuntimeError(f"{width}x{height}: only {made} different puzzles found")
            rng = random.Random(f"{seed}:{kind}:{width}x{height}:{attempt}")
            attempt += 1
            if kind == "numberlink":
                spec = _make_numberlink(rng, width, height, pairs)
            else:
                spec = _make_tiling(rng, width, height, holes, pentominoes)
            key = json.dumps(spec, sort_keys=True)
            if key in seen:
                continue
            seen.add(key)
            # Everything below is about the puzzle as a reader will rebuild it.
            puzzle = load_puzzle(kind, spec)
            solution = next(puzzle.solutions(1))
            levels.append({
                "level": 0,
                "size": f"{width}x{height}",
                "puzzle": spec,
                "rating": difficulty.rate(puzzle),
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
            "levels": levels}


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


def verify(pack: dict) -> list[str]:
    """Problems with a pack ([] if every level is valid, provably unique and in
    order). Ratings are read, not recomputed. Needs only the standard library."""
    problems = []
    try:
        if pack["format"] != FORMAT or pack["version"] != VERSION:
            return ["not a level pack this version understands"]
        kind, levels = pack["type"], pack["levels"]
        for number, level in enumerate(levels, 1):
            if level["level"] != number:
                problems.append(f"level {number}: numbered {level['level']}")
            try:
                puzzle = load_puzzle(kind, level["puzzle"])
                solution = load_solution(kind, level["solution"])
                found = certify.verify(puzzle, solution, level["proof"])
            except (ValueError, KeyError, TypeError) as error:
                found = [f"unreadable: {error!r}"]
            problems += [f"level {number}: {p}" for p in found]
        if [_order(level) for level in levels] != sorted(_order(level) for level in levels):
            problems.append("levels are not ordered easiest first")
    except (KeyError, TypeError, ValueError) as error:
        problems.append(f"malformed pack: {error!r}")
    return problems

"""The JSON interface the web page calls (it runs this package in the browser).

``handle(request)`` takes and returns JSON text. It never raises for bad input:
the reply is ``{"ok": false, "error": "..."}`` with a message meant for the
person using the page.

Requests::

    {"op": "solve", "type": "numberlink", "grid": text, "fill": true}
    {"op": "solve", "type": "tiling", "board": text, "pieces": [text, ...],
     "rotate": true, "reflect": false, "useAll": true}
    {"op": "solve", "type": "starbattle", "grid": text, "stars": 1}
    {"op": "rate",  ...the same puzzle fields...}
    {"op": "generate", "type": "starbattle", "size": 8, "stars": 1, "seed": 5}

A solve replies ``{"ok": true, "status": "none" | "unique" | "multiple",
"solution": ..., "text": ..., "reason": ...}``; ``text`` is what the command
line prints for that solution. A generate replies ``{"ok": true, "grid": ...}``.
"""

from __future__ import annotations

import json
import random
import re

from . import difficulty, gridfmt, numberlink_sat, starbattle
from .numberlink import Numberlink
from .starbattle import StarBattle
from .tiling import Tiling

MAX_SIDE = 30
MAX_PIECES = 200
MAX_STARS = 3
#: Board sizes the page will make a Star Battle puzzle for, by stars: beyond
#: these the browser takes minutes.
MAKES = {1: (4, 12), 2: (8, 10)}


class Refused(ValueError):
    """Input the page cannot work with; the message is shown as it stands."""


def _guard(text, what: str) -> str:
    """Check the size of grid text before building it (``999999999`` is short
    to type and huge to expand)."""
    if not isinstance(text, str) or not text.strip():
        raise Refused(f"The {what} is empty.")
    if len(text) > 20_000:
        raise Refused(f"The {what} is too long.")
    rows = [r for r in text.replace("\\", "").replace(";", ".").split(".") if r.strip(" ,")]
    if len(rows) > MAX_SIDE:
        raise Refused(f"The {what} has more than {MAX_SIDE} rows.")
    for row in rows:
        width = 0
        for token in row.split(","):
            token = token.strip()
            if not token:
                continue
            if re.fullmatch(r"[+-]?\d+", token):
                width += MAX_SIDE + 1 if len(token) > 6 else max(1, abs(int(token)))
            else:
                if len(token) > 8:
                    raise Refused(f"The label {token[:8]!r}... is too long.")
                width += 1
        if width > MAX_SIDE:
            raise Refused(f"The {what} is wider than {MAX_SIDE} squares.")
    return text


def _numberlink(request: dict) -> Numberlink:
    text = _guard(request.get("grid"), "grid")
    try:
        puzzle = Numberlink.from_text(text, fill=bool(request.get("fill", True)))
    except ValueError as error:
        message = str(error)
        match = re.fullmatch(r"label '(.*)' needs exactly two endpoints, has (\d+)", message)
        if match:
            label, count = match.groups()
            message = (f"Letter {label} is on {count} square{'s' if count != '1' else ''}; "
                       "each letter needs exactly two.")
        raise Refused(message) from None
    if not puzzle.pairs:
        raise Refused("Place at least one pair of letters.")
    return puzzle


def _tiling(request: dict) -> Tiling:
    board = _guard(request.get("board"), "board")
    pieces = request.get("pieces")
    if not isinstance(pieces, list) or not pieces:
        raise Refused("Add at least one piece.")
    if len(pieces) > MAX_PIECES:
        raise Refused(f"More than {MAX_PIECES} pieces.")
    for number, piece in enumerate(pieces, 1):
        rows = gridfmt.parse(_guard(piece, f"piece {number}"))
        if not gridfmt.cells_of(rows, keep=lambda c: c is gridfmt.OPEN):
            raise Refused(f"Piece {number} has no squares.")
    if not gridfmt.cells_of(gridfmt.parse(board), keep=lambda c: c is gridfmt.OPEN):
        raise Refused("The board has no squares to cover.")
    return Tiling.from_text(board, pieces, rotate=bool(request.get("rotate")),
                            reflect=bool(request.get("reflect")),
                            use_all=bool(request.get("useAll", True)))


def _starbattle(request: dict) -> StarBattle:
    text = _guard(request.get("grid"), "grid")
    stars = request.get("stars", 1)
    if type(stars) is not int or not 1 <= stars <= MAX_STARS:
        raise Refused(f"Choose from 1 to {MAX_STARS} stars.")
    rows = gridfmt.parse(text)
    if any(cell is gridfmt.OPEN or cell is gridfmt.WALL for row in rows for cell in row):
        raise Refused("Every square has to be in a region.")
    if len(rows) != len(rows[0]):
        raise Refused("A Star Battle board has to be square.")
    return StarBattle(rows, stars)


def puzzle_from(request: dict):
    kind = request.get("type")
    if kind == "numberlink":
        return _numberlink(request)
    if kind == "tiling":
        return _tiling(request)
    if kind == "starbattle":
        return _starbattle(request)
    raise Refused(f"Unknown puzzle type {kind!r}.")


def _why_none(puzzle) -> str:
    """A reason a person can check, when a cheap one exists."""
    if isinstance(puzzle, Numberlink):
        cut = puzzle.cut_off()
        if cut:
            return f"Walls cut the two {cut} squares off from each other."
        if not puzzle.parity_ok():
            return ("Colour the squares like a chessboard: the paths could never use the "
                    "right number of black and white squares"
                    + (" in every walled-off area." if puzzle.walls else "."))
        return ""
    if isinstance(puzzle, StarBattle):
        if len(puzzle.regions) != puzzle.width:
            return (f"A {puzzle.width} × {puzzle.width} board needs exactly {puzzle.width} "
                    f"regions; this one has {len(puzzle.regions)}.")
        for label, cells in puzzle.regions.items():
            if len(cells) < puzzle.stars:
                return f"Region {label} has fewer squares than the {puzzle.stars} stars it needs."
        return ""
    have = sum(len(p.cells) * p.count for p in puzzle.pieces)
    need = len(puzzle.board)
    if (have != need and puzzle.use_all) or have < need:
        return f"The pieces cover {have} squares and the board has {need}."
    useless = [p.name for p in puzzle.pieces if not puzzle.fits()[p.name]]
    if useless and puzzle.use_all:
        return f"Piece {useless[0]} does not fit anywhere on the board."
    return ""


def _engine() -> str | None:
    """python-sat where the page ships it, else the built-in solver."""
    return None if numberlink_sat.available() else "builtin"


def _solve(puzzle) -> dict:
    solutions = []
    reason = _why_none(puzzle)
    if not reason:
        if isinstance(puzzle, Numberlink):
            found = puzzle.solutions(2, backend="sat" if _engine() is None else "builtin")
        else:
            found = puzzle.solutions(2)
        solutions.extend(found)
    status = ("none", "unique", "multiple")[len(solutions)]
    reply = {"ok": True, "status": status, "reason": reason, "solution": None, "text": ""}
    if solutions:
        first = solutions[0]
        reply["text"] = puzzle.render(first)
        if isinstance(puzzle, Numberlink):
            reply["solution"] = {label: [list(c) for c in path] for label, path in first.items()}
        elif isinstance(puzzle, StarBattle):
            reply["solution"] = sorted((list(c) for c in first), key=lambda c: (c[1], c[0]))
        else:
            reply["solution"] = [[name, sorted(list(c) for c in cells)] for name, cells in first]
    return reply


def _rate(puzzle) -> dict:
    rating = difficulty.rate(puzzle, _engine(), lookahead=False)
    return {"ok": True, "rating": rating, "words": difficulty.words(rating["score"])}


def _generate(request: dict) -> dict:
    if request.get("type") != "starbattle":
        raise Refused("The page only makes Star Battle puzzles.")
    stars, size, seed = request.get("stars"), request.get("size"), request.get("seed")
    if type(stars) is not int or stars not in MAKES:
        raise Refused("The page makes puzzles with 1 or 2 stars.")
    low, high = MAKES[stars]
    if type(size) is not int or not low <= size <= high:
        raise Refused(f"With {stars} star{'s' if stars > 1 else ''}, the page makes boards from "
                      f"{low} × {low} to {high} × {high}.")
    if type(seed) is not int:
        raise Refused("Malformed request.")
    try:
        puzzle = starbattle.generate(random.Random(seed), size, stars)
    except RuntimeError:
        raise Refused("No puzzle was found this time. Try again.") from None
    return {"ok": True, "grid": puzzle.to_text()}


def handle(request: str) -> str:
    try:
        data = json.loads(request)
        if not isinstance(data, dict):
            raise Refused("Malformed request.")
        op = data.get("op")
        if op == "generate":
            reply = _generate(data)
        elif op in ("solve", "rate"):
            puzzle = puzzle_from(data)
            reply = _solve(puzzle) if op == "solve" else _rate(puzzle)
        else:
            raise Refused(f"Unknown operation {op!r}.")
    except (RecursionError, MemoryError):
        reply = {"ok": False, "error": "This puzzle is too large to solve here."}
    except (ValueError, TypeError, ImportError) as error:
        reply = {"ok": False, "error": str(error)}
    return json.dumps(reply)

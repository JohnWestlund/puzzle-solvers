"""The JSON interface the web page calls (it runs this package in the browser).

``handle(request)`` takes and returns JSON text. It never raises for bad input:
the reply is ``{"ok": false, "error": "..."}`` with a message meant for the
person using the page.

Requests::

    {"op": "solve", "type": "numberlink", "grid": text, "fill": true}
    {"op": "solve", "type": "tiling", "board": text, "pieces": [text, ...],
     "rotate": true, "reflect": false, "useAll": true}
    {"op": "rate",  ...the same puzzle fields...}

A solve replies ``{"ok": true, "status": "none" | "unique" | "multiple",
"solution": ..., "text": ..., "reason": ...}``; ``text`` is what the command
line prints for that solution.
"""

from __future__ import annotations

import json
import re

from . import difficulty, gridfmt, numberlink_sat
from .numberlink import Numberlink
from .tiling import Tiling

MAX_SIDE = 30
MAX_PIECES = 200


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


def puzzle_from(request: dict):
    kind = request.get("type")
    if kind == "numberlink":
        return _numberlink(request)
    if kind == "tiling":
        return _tiling(request)
    raise Refused(f"Unknown puzzle type {kind!r}.")


def _why_none(puzzle) -> str:
    """A reason a person can check, when a cheap one exists."""
    if isinstance(puzzle, Numberlink):
        if not puzzle.parity_ok():
            return ("Colour the squares like a chessboard: the paths could never use the "
                    "right number of black and white squares"
                    + (" in every walled-off area." if puzzle.walls else "."))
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
        else:
            reply["solution"] = [[name, sorted(list(c) for c in cells)] for name, cells in first]
    return reply


def _words(score: float) -> str:
    """Bands for difficulty.rate()'s score; see docs/RATING.md."""
    for limit, word in ((1, "very easy"), (4, "easy"), (7, "medium"), (10, "hard")):
        if score < limit:
            return word
    return "very hard"


def _rate(puzzle) -> dict:
    rating = difficulty.rate(puzzle, _engine(), lookahead=False)
    return {"ok": True, "rating": rating, "words": _words(rating["score"])}


def handle(request: str) -> str:
    try:
        data = json.loads(request)
        if not isinstance(data, dict):
            raise Refused("Malformed request.")
        op = data.get("op")
        if op not in ("solve", "rate"):
            raise Refused(f"Unknown operation {op!r}.")
        puzzle = puzzle_from(data)
        reply = _solve(puzzle) if op == "solve" else _rate(puzzle)
    except (RecursionError, MemoryError):
        reply = {"ok": False, "error": "This puzzle is too large to solve here."}
    except (ValueError, TypeError, ImportError) as error:
        reply = {"ok": False, "error": str(error)}
    return json.dumps(reply)

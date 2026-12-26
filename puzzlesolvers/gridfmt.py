"""The run-length grid text format shared by every puzzle.

Rows are separated by ``.`` (or ``;``); tokens in a row by ``,``.

* a positive number ``n`` is n open cells
* a negative number ``-n`` is n wall cells (``0`` is one wall cell)
* any other token is a label that occupies one cell (an endpoint, say)

Short rows are padded with walls. A leading backslash, which shells need to
pass a value starting with ``-``, is ignored. Numbers are always decimal.

Example: ``A,3,B.1,-1,3.A,4`` is a 5x3 grid with one wall.
"""

from __future__ import annotations

import re

OPEN = True
WALL = False
_INT = re.compile(r"^[+-]?\d+$")
#: Far beyond anything solvable; stops a few characters asking for all memory.
MAX_CELLS = 1_000_000

Cell = tuple  # (x, y): x is the column, y the row, (0, 0) top left


def parse(text: str) -> list[list]:
    """Parse grid text into rows of OPEN, WALL or label strings (grid[y][x])."""
    text = text.replace("\\", "").replace(";", ".").strip()
    if not text:
        raise ValueError("empty grid text")
    rows: list[list] = []
    cells = 0
    for raw in text.split("."):
        row: list = []
        for token in raw.split(","):
            token = token.strip()
            if not token:
                continue
            if _INT.match(token):
                digits = token.lstrip("+-").lstrip("0") or "0"
                if len(digits) > 7:             # int() gives up on thousands
                    raise ValueError("grid text describes too many cells")
                n = -int(digits) if token.startswith("-") else int(digits)
                if len(row) + abs(n) > MAX_CELLS:       # before making the list
                    raise ValueError("grid text describes too many cells")
                row.extend([OPEN] * n if n > 0 else [WALL] * max(1, -n))
            else:
                row.append(token)
        if row:
            rows.append(row)
            cells += len(row)
            if cells > MAX_CELLS:
                raise ValueError("grid text describes too many cells")
    if not rows:
        raise ValueError("grid text has no cells")
    width = max(len(r) for r in rows)
    if width * len(rows) > MAX_CELLS:                   # short rows are padded
        raise ValueError("grid text describes too many cells")
    for r in rows:
        r.extend([WALL] * (width - len(r)))
    return rows


def format(rows: list[list]) -> str:  # noqa: A001 - mirrors parse()
    """Inverse of :func:`parse`."""
    out = []
    for row in rows:
        tokens: list[str] = []
        run_kind, run_len = None, 0
        for cell in row:
            if cell is OPEN or cell is WALL:
                if cell is run_kind:
                    run_len += 1
                    continue
                if run_kind is not None:
                    tokens.append(str(run_len if run_kind else -run_len))
                run_kind, run_len = cell, 1
            else:
                if run_kind is not None:
                    tokens.append(str(run_len if run_kind else -run_len))
                run_kind, run_len = None, 0
                tokens.append(str(cell))
        if run_kind is not None:
            tokens.append(str(run_len if run_kind else -run_len))
        out.append(",".join(tokens) or "0")  # an all-wall row keeps its place
    return ".".join(out)


def cells_of(rows: list[list], keep=lambda cell: cell is not WALL) -> set:
    """The (x, y) cells whose value passes ``keep``."""
    return {(x, y) for y, row in enumerate(rows) for x, cell in enumerate(row)
            if keep(cell)}


def shape_text(cells) -> str:
    """Grid text for a set of cells (a piece or a board), cropped to its box."""
    cells = set(cells)
    if not cells:
        raise ValueError("no cells")
    x0 = min(x for x, _ in cells)
    y0 = min(y for _, y in cells)
    w = max(x for x, _ in cells) - x0 + 1
    h = max(y for _, y in cells) - y0 + 1
    rows = [[OPEN if (x + x0, y + y0) in cells else WALL for x in range(w)]
            for y in range(h)]
    # drop trailing walls; parse() pads them back
    for row in rows:
        while row and row[-1] is WALL:
            row.pop()
    return format(rows)

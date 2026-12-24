#!/usr/bin/env python3
"""Puzzles of growing size for measure.mjs to time in the browser. Writes
limits.json. Needs python-sat (to generate the large ones quickly)."""

import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))

from puzzlesolvers import tiling  # noqa: E402
from puzzlesolvers.numberlink import generate  # noqa: E402

groups = {}
for side, pairs in ((8, 8), (10, 11), (12, 13), (14, 15), (16, 20)):
    groups[f"Numberlink {side}x{side}, one answer"] = [
        {"paste": generate(random.Random(seed), side, side, pairs).to_text()} for seed in range(10)]
# Two paths that must cross, the worst kind of puzzle, inside a ring of walls so
# that no end is on the edge of the grid, where it would be seen at once.
for side in (8, 10, 12):
    wall = f"-{side + 2}"
    rows = [f"A,{side - 2},B", *[str(side)] * (side - 2), f"B,{side - 2},A"]
    ringed = [wall, *(f"-1,{row},-1" for row in rows), wall]
    groups[f"Numberlink {side}x{side}, no answer"] = [{"paste": "\\" + ".".join(ringed)}]
for width, height in ((8, 8), (10, 10), (14, 14)):
    found = []
    for seed in range(5):
        board, pieces = tiling.generate(random.Random(seed), width, height,
                                        holes=(width * height) % 4).to_text()
        found.append({"paste": "-b '%s' -p %s --rotate" % (
            board, " ".join(f"'{p}'" for p in pieces))})
    groups[f"Tiling {width}x{height}, tetrominoes"] = found
(HERE / "limits.json").write_text(json.dumps(groups))
print({name: len(items) for name, items in groups.items()})

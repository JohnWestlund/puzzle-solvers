#!/usr/bin/env python3
"""Ask the command line about many puzzles, for agreement.spec.mjs to compare
with what the page says. Writes cases.json; the same seed gives the same cases."""

import json
import os
import random
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))

from puzzlesolvers import Numberlink, StarBattle, Tiling, starbattle, tiling  # noqa: E402
from puzzlesolvers.numberlink import generate  # noqa: E402


def quoted(text: str) -> str:
    return "'" + ("\\" if text.startswith("-") else "") + text + "'"


def numberlinks(rng):
    """(puzzle, fill): generated ones, broken ones, walls and no-fill."""
    for size in (4, 5, 6, 7, 8, 9):
        for _ in range(6):
            yield generate(rng, size, size, size - 1 if size > 5 else 4)
    yield from (generate(rng, 6, 5, 4, walls={(2, 2), (3, 2)}) for _ in range(6))
    yield from (generate(rng, 10, 10, 11) for _ in range(4))
    yield from (generate(rng, 12, 12, 13) for _ in range(3))
    made = 0
    while made < 40:                        # random endpoints: often 0 or many answers
        w, h = rng.randint(2, 6), rng.randint(2, 6)
        cells = [(x, y) for y in range(h) for x in range(w)]
        rng.shuffle(cells)
        walls = cells[:rng.choice((0, 0, 1, 2))]
        rest = cells[len(walls):]
        pairs = rng.randint(1, max(1, min(4, len(rest) // 2)))
        if len(rest) < 2 * pairs:
            continue
        made += 1
        yield Numberlink(w, h, {chr(65 + k): (rest[2 * k], rest[2 * k + 1]) for k in range(pairs)},
                         walls, fill=rng.random() < 0.75)


def tilings(rng):
    made = 0
    while made < 24:
        w, h = rng.randint(3, 6), rng.randint(3, 5)
        try:
            p = tiling.generate(rng, w, h, holes=(w * h) % 4 + (4 if w * h > 16 and made % 2 else 0),
                                reflect=made % 3 == 0, unique=made % 2 == 0, max_tries=50)
        except RuntimeError:                # no unique puzzle of this size: draw again
            continue
        made += 1
        yield p
    for n in range(8):                      # a piece moved: often no answer
        p = tiling.generate(rng, 5, 4, holes=4)
        board = sorted(p.board)
        gone = rng.choice(board)
        cells = [(x, y) for y in range(4) for x in range(5)]
        added = rng.choice([c for c in cells if c not in p.board])
        yield Tiling((set(board) - {gone}) | {added}, p.pieces, rotate=p.rotate,
                     reflect=p.reflect)


def starbattles(rng):
    """(puzzle): unique ones, ones with a square moved (often none) and plain stripes."""
    made = [starbattle.generate(rng, size, 1) for size in (5, 6, 7, 8, 9) for _ in range(3)]
    made += [starbattle.generate(rng, size, 2) for size in (8, 9) for _ in range(2)]
    yield from made
    for n, p in enumerate(made[:16]):
        labels = [list(row) for row in p.grid]
        # squares pass to the next region: half of these until no answer is left
        while True:
            x, y = rng.randrange(p.width - 1), rng.randrange(p.width)
            if labels[y][x] == labels[y][x + 1]:
                continue
            labels[y][x] = labels[y][x + 1]
            changed = StarBattle(labels, p.stars)
            if n % 2 or not changed.count(1):
                break
        yield changed
    for size in (4, 5):
        yield StarBattle([[chr(65 + y)] * size for y in range(size)], 1)


def command_line(args: list[str]) -> str:
    done = subprocess.run([sys.executable, "-m", "puzzlesolvers", *args], cwd=ROOT,
                          capture_output=True, text=True, timeout=600,
                          env={**os.environ, "PYTHONHASHSEED": "0"})
    if done.returncode not in (0, 1) or "Traceback" in done.stderr:
        raise SystemExit(f"{args}: {done.stderr}")
    return done.stdout


def answer(args: list[str]) -> tuple[str, str, float | None]:
    """Verdict, first solution and difficulty score, as the command line prints them."""
    out = command_line(args + ["-m", "2", "--backend", "builtin", "--difficulty"])
    score = re.search(r"^Difficulty: .*\(score ([\d.]+)\)$", out, flags=re.M)
    out = out[:score.start()] if score else out
    blocks = re.split(r"^Solution \d+:\n", out, flags=re.M)[1:]
    status = ("none", "unique", "multiple")[len(blocks)]
    return status, blocks[0].strip() if blocks else "", float(score[1]) if score else None


def main() -> None:
    rng = random.Random(2026)
    cases = []
    for p in numberlinks(rng):
        grid = p.to_text()
        args = ["numberlink", "-g", ("\\" if grid[0] == "-" else "") + grid]
        paste = f"-g {quoted(grid)}" + ("" if p.fill else " --no-fill")
        status, text, score = answer(args + ([] if p.fill else ["--no-fill"]))
        cases.append({"type": "numberlink", "paste": paste, "status": status, "text": text,
                      "score": score})
    for p in tilings(rng):
        board, pieces = p.to_text()
        flags = (["--rotate"] if p.rotate else []) + (["--reflect"] if p.reflect else [])
        args = ["tiling", "-b", ("\\" if board[0] == "-" else "") + board, "-p",
                *(("\\" if t[0] == "-" else "") + t for t in pieces), *flags]
        paste = " ".join(["-b", quoted(board), "-p", *map(quoted, pieces), *flags])
        status, text, score = answer(args)
        cases.append({"type": "tiling", "paste": paste, "status": status, "text": text,
                      "score": score})
    for p in starbattles(rng):
        grid = p.to_text()
        status, text, score = answer(["starbattle", "-g", grid, "--stars", str(p.stars)])
        cases.append({"type": "starbattle", "paste": f"-g {quoted(grid)} --stars {p.stars}",
                      "status": status, "text": text, "score": score})
    (HERE / "cases.json").write_text(json.dumps(cases, indent=1))
    kinds = {}
    for c in cases:
        key = (c["type"], c["status"])
        kinds[key] = kinds.get(key, 0) + 1
    print(len(cases), "cases:", ", ".join(f"{t} {s} {n}" for (t, s), n in sorted(kinds.items())))


if __name__ == "__main__":
    main()

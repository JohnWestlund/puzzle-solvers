"""Command line: python -m puzzlesolvers {numberlink,tiling} ...

Examples
  python -m puzzlesolvers numberlink -g 'A,3,B.5.A,3,B'
  python -m puzzlesolvers numberlink --generate 7x7 --pairs 7 --seed 3
  python -m puzzlesolvers tiling -b '4.4' -p '2.2' '2.2'
  python -m puzzlesolvers tiling --generate 8x6 --holes 4 --unique --seed 1

Grid strings that start with '-' need a leading backslash in most shells.
"""

from __future__ import annotations

import argparse
import random
import sys

from . import numberlink_sat
from .core import Rating
from .numberlink import BACKENDS, LARGE, Numberlink
from .numberlink import generate as generate_numberlink
from .tiling import PENTOMINOES, TETROMINOES, Tiling
from .tiling import generate as generate_tiling


def _size(text: str) -> tuple[int, int]:
    try:
        w, h = text.lower().split("x")
        return int(w), int(h)
    except ValueError:
        raise argparse.ArgumentTypeError("size must look like 7x7") from None


def _print_rating(r: Rating) -> None:
    status = "unique" if r.unique else ("several solutions" if r.solvable else "unsolvable")
    print(f"Rating: {status}; score {r.score} (states {r.nodes}, guesses {r.guesses}, "
          f"deepest guess chain {r.max_guess_depth})")


def numberlink_main(argv: list[str] | None = None, prog: str | None = None) -> int:
    ap = argparse.ArgumentParser(prog=prog, description="Numberlink / Flow solver")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("-g", "--grid", help="grid string, e.g. 'A,3,B.5.A,3,B'")
    src.add_argument("--generate", type=_size, metavar="WxH", help="generate a puzzle")
    ap.add_argument("--pairs", type=int, help="pairs to generate (default: width)")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--no-fill", action="store_true", help="don't require every cell to be used")
    ap.add_argument("-m", "--max", type=int, default=1, help="solutions to print (-1 for all)")
    ap.add_argument("-c", "--color", action="store_true")
    ap.add_argument("-v", "--verbose", action="count", default=0, help="also print the rating")
    ap.add_argument("--backend", choices=BACKENDS, default="auto",
                    help="solver: auto takes SAT when python-sat is installed")
    args = ap.parse_args(argv)
    if args.max == 0:
        ap.error("-m must be at least 1, or -1 for all")
    if args.backend == "sat" and not numberlink_sat.available():
        ap.error("--backend sat needs python-sat: pip install python-sat")

    if args.generate:
        w, h = args.generate
        puzzle = generate_numberlink(random.Random(args.seed), w, h, args.pairs or w)
        print(f"Puzzle: {puzzle.to_text()}")
    else:
        puzzle = Numberlink.from_text(args.grid, fill=not args.no_fill)
    print(puzzle.render(color=args.color))
    print()
    limit = None if args.max < 0 else args.max
    n = 0
    for n, sol in enumerate(puzzle.solutions(limit, backend=args.backend), 1):
        print(f"Solution {n}:")
        print(puzzle.render(sol, color=args.color))
        print()
    if n == 0:
        print("No solution.")
    if args.verbose or args.generate:
        if puzzle.open_cells > LARGE:
            print("Rating: not computed for grids this large")
        else:
            _print_rating(puzzle.rate())
    return 0 if n else 1


def tiling_main(argv: list[str] | None = None, prog: str | None = None) -> int:
    ap = argparse.ArgumentParser(prog=prog, description="Polyomino tiling solver")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("-b", "--board", help="board string; open cells are cells to cover")
    src.add_argument("--generate", type=_size, metavar="WxH", help="generate a puzzle")
    ap.add_argument("-p", "--pieces", nargs="*", default=[], help="piece strings")
    ap.add_argument("--rotate", action="store_true", help="pieces may rotate")
    ap.add_argument("--reflect", action="store_true", help="pieces may be mirrored")
    ap.add_argument("--holes", type=int, default=0, help="holes when generating")
    ap.add_argument("--pentominoes", action="store_true", help="generate with pentominoes")
    ap.add_argument("--unique", action="store_true", help="generate only unique puzzles")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("-s", "--solve", action="store_true", help="(kept for old commands; always on)")
    ap.add_argument("-m", "--max", type=int, default=1, help="solutions to print (-1 for all)")
    ap.add_argument("-c", "--color", action="store_true")
    ap.add_argument("-v", action="count", default=0, help="also print fits and the rating")
    args = ap.parse_args(argv)

    if args.generate:
        w, h = args.generate
        puzzle = generate_tiling(random.Random(args.seed), w, h,
                                 shapes=PENTOMINOES if args.pentominoes else TETROMINOES,
                                 holes=args.holes, rotate=True, reflect=args.reflect,
                                 unique=args.unique)
        board, pieces = puzzle.to_text()
        print("Puzzle: -b '%s' -p %s --rotate%s" % (board, " ".join(f"'{p}'" for p in pieces),
                                                    " --reflect" if args.reflect else ""))
    else:
        puzzle = Tiling.from_text(args.board, args.pieces, rotate=args.rotate,
                                  reflect=args.reflect)
    print("Board:")
    print(puzzle.render([], color=args.color))
    print()
    if args.v:
        for name, fits in puzzle.fits().items():
            print(f"Piece {name} fits {fits} ways.")
        print()
    limit = None if args.max < 0 else args.max
    n = 0
    for n, sol in enumerate(puzzle.solutions(limit), 1):
        print(f"Solution {n}:")
        print(puzzle.render(sol, color=args.color))
        print()
    if n == 0:
        print("No solution.")
    if args.v or args.generate:
        _print_rating(puzzle.rate())
    return 0 if n else 1


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    commands = {"numberlink": numberlink_main, "flow": numberlink_main, "tiling": tiling_main}
    if not argv or argv[0] not in commands:
        print(__doc__)
        return 2
    return commands[argv[0]](argv[1:], prog=f"puzzlesolvers {argv[0]}")

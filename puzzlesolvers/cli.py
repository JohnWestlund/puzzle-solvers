"""Command line: python -m puzzlesolvers {numberlink,tiling,starbattle,pack,check-pack} ...

Examples
  python -m puzzlesolvers numberlink -g 'A,3,B.5.A,3,B'
  python -m puzzlesolvers numberlink --generate 7x7 --pairs 7 --seed 3
  python -m puzzlesolvers tiling -b '4.4' -p '2.2' '2.2'
  python -m puzzlesolvers tiling --generate 8x6 --holes 4 --unique --seed 1
  python -m puzzlesolvers starbattle --generate 8x8 --seed 1
  python -m puzzlesolvers starbattle -g 'A,A,A,A.B,B,B,A.C,C,D,D.C,C,D,D'
  python -m puzzlesolvers pack numberlink --sizes 8x8 10x10 --count 5 --seed 1 -o pack.json
  python -m puzzlesolvers check-pack pack.json

Grid strings that start with '-' need a leading backslash in most shells.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys

from . import difficulty, numberlink_sat, pack
from .core import Rating
from .numberlink import BACKENDS, LARGE, Numberlink
from .numberlink import generate as generate_numberlink
from .starbattle import StarBattle
from .starbattle import generate as generate_starbattle
from .tiling import PENTOMINOES, TETROMINOES, Tiling, squares
from .tiling import generate as generate_tiling


def _size(text: str) -> tuple[int, int]:
    try:
        w, h = text.lower().split("x")
        return int(w), int(h)
    except ValueError:
        raise argparse.ArgumentTypeError("size must look like 7x7") from None


def _quoted(text: str) -> str:
    """A grid string as it can be pasted back: a leading "-" needs a backslash,
    or it is taken for an option."""
    return "'%s%s'" % ("\\" if text.startswith("-") else "", text)


def _print_rating(r: Rating) -> None:
    status = "unique" if r.unique else ("several solutions" if r.solvable else "unsolvable")
    print(f"Rating: {status}; score {r.score} (states {r.nodes}, guesses {r.guesses}, "
          f"deepest guess chain {r.max_guess_depth})")


def _print_difficulty(puzzle, backend: str) -> None:
    """The score the web page and level packs use. ``backend="builtin"`` gives
    the page's numbers."""
    builtin = backend == "builtin" or not numberlink_sat.available()
    score = difficulty.rate(puzzle, "builtin" if builtin else None, lookahead=False)["score"]
    print(f"Difficulty: {difficulty.words(score)} (score {score:.2f})")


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
                    help="solver: auto takes SAT when python-sat is installed; "
                         "builtin is the pure-Python SAT solver the web page uses")
    ap.add_argument("--difficulty", action="store_true",
                    help="also print the difficulty as the web page and level packs score it")
    args = ap.parse_args(argv)
    if args.max == 0:
        ap.error("-m must be at least 1, or -1 for all")
    if args.backend == "sat" and not numberlink_sat.available():
        ap.error("--backend sat needs python-sat: pip install python-sat")

    if args.generate:
        w, h = args.generate
        try:
            puzzle = generate_numberlink(random.Random(args.seed), w, h,
                                         w if args.pairs is None else args.pairs)
        except (RuntimeError, ValueError, ImportError) as error:
            print(f"error: {error}", file=sys.stderr)
            return 1
        print(f"Puzzle: {puzzle.to_text()}")
    else:
        puzzle = Numberlink.from_text(args.grid, fill=not args.no_fill)
    print(puzzle.render(color=args.color))
    print()
    limit = None if args.max < 0 else args.max
    backend = args.backend
    if (args.grid and backend == "auto" and not numberlink_sat.available()
            and puzzle.open_cells > LARGE):
        print("note: without python-sat this uses the plain search, which can take very long "
              "on a large grid; --backend builtin is usually far faster", file=sys.stderr)
    if (args.generate and backend == "auto" and not numberlink_sat.available()
            and puzzle.open_cells > LARGE):
        backend = "builtin"        # the plain search may never finish what was just made
    n = 0
    for n, sol in enumerate(puzzle.solutions(limit, backend=backend), 1):
        print(f"Solution {n}:")
        print(puzzle.render(sol, color=args.color))
        print()
    if n == 0:
        print(f"No solution. {puzzle.why_unsolvable()}".rstrip())
    if args.verbose or args.generate:
        if puzzle.open_cells <= LARGE:
            _print_rating(puzzle.rate())
        elif not n:       # the score solves it 8 times over, without the quick checks
            print("Rating: unsolvable")
        else:
            builtin = args.backend == "builtin" or not numberlink_sat.available()
            look = difficulty.rate(puzzle, "builtin" if builtin else None)
            print(f"Difficulty: score {look['score']} (mean SAT conflicts {look['conflicts']}, "
                  f"look-ahead rounds {look['lookahead']['rounds']}, "
                  f"left open {look['lookahead']['undecided']})")
    if args.difficulty and n:
        _print_difficulty(puzzle, args.backend)
    return 0 if n else 1


#: Squares on a board the tiling command will take on; far more than it can
#: solve, few enough not to exhaust memory. Generating costs much more.
MAX_BOARD, MAX_GENERATE = 10_000, 2_500
TOO_LARGE = "this puzzle is too large to solve"


class _TilingParser(argparse.ArgumentParser):
    argv: list[str] = []

    def error(self, message):
        # "-1,2" reads as an option, and argparse only says a value is missing.
        dashed = re.compile(r"-\d+[,.;]")             # a lone "-1" is read as a number
        culprits = (message.split(":", 1)[1].split() if message.startswith("unrecognized")
                    else self.argv if "expected one argument" in message else [])
        if any(dashed.match(word) for word in culprits):
            message += ". A value that starts with '-' needs a backslash: '\\-1,2'"
        super().error(message)


def tiling_main(argv: list[str] | None = None, prog: str | None = None) -> int:
    ap = _TilingParser(prog=prog, description="Polyomino tiling solver")
    ap.argv = list(sys.argv[1:] if argv is None else argv)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("-b", "--board", help="board string; open cells are cells to cover")
    src.add_argument("--generate", type=_size, metavar="WxH", help="generate a puzzle")
    ap.add_argument("-p", "--pieces", nargs="*", action="extend", default=[],
                    help="piece strings")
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
    ap.add_argument("--difficulty", action="store_true",
                    help="also print the difficulty as the web page and level packs score it")
    ap.add_argument("--backend", choices=("auto", "builtin"), default="auto",
                    help="SAT solver for --difficulty; builtin gives the web page's numbers")
    args = ap.parse_args(argv)
    if args.max == 0:
        ap.error("-m must be at least 1, or -1 for all")
    try:
        return _tiling(ap, args)
    except (RecursionError, MemoryError):
        ap.exit(2, f"{ap.prog}: error: {TOO_LARGE}\n")


def _tiling(ap: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    if args.generate:
        w, h = args.generate
        if w < 1 or h < 1:
            ap.error("--generate needs a width and height of 1 or more")
        if w * h > MAX_GENERATE:
            ap.error(f"--generate makes boards of up to {MAX_GENERATE} squares")
        if not 0 <= args.holes < w * h:
            ap.error(f"--holes must be from 0 to {w * h - 1} on a {w}x{h} board")
        size = 5 if args.pentominoes else 4         # otherwise the search never ends
        if (w * h - args.holes) % size:
            ap.error(f"no puzzle found: {w * h - args.holes} squares to cover do not divide "
                     f"into pieces of {size}")
        try:
            puzzle = generate_tiling(random.Random(args.seed), w, h,
                                     shapes=PENTOMINOES if args.pentominoes else TETROMINOES,
                                     holes=args.holes, rotate=True, reflect=args.reflect,
                                     unique=args.unique)
        except RuntimeError:
            ap.error("no puzzle found; try another size, --holes or --seed")
        board, pieces = puzzle.to_text()
        print("Puzzle: -b %s -p %s --rotate%s" % (_quoted(board), " ".join(map(_quoted, pieces)),
                                                  " --reflect" if args.reflect else ""))
    else:
        try:
            if len(squares(args.board, "The board")) > MAX_BOARD:
                ap.error(TOO_LARGE)
            if not args.pieces:
                ap.error("give at least one piece with -p")
            puzzle = Tiling.from_text(args.board, args.pieces, rotate=args.rotate,
                                      reflect=args.reflect)
        except ValueError as error:
            ap.error(str(error))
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
    if args.difficulty and n:
        _print_difficulty(puzzle, args.backend)
    return 0 if n else 1


def starbattle_main(argv: list[str] | None = None, prog: str | None = None) -> int:
    ap = argparse.ArgumentParser(prog=prog, description="Star Battle solver")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("-g", "--grid", help="the regions as a grid string, e.g. 'A,A,B.A,C,B.C,C,B'")
    src.add_argument("--generate", type=_size, metavar="NxN", help="generate a unique puzzle")
    ap.add_argument("--stars", type=int, default=1, help="stars in each row, column and region")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("-m", "--max", type=int, default=1, help="solutions to print (-1 for all)")
    ap.add_argument("-c", "--color", action="store_true")
    ap.add_argument("-v", "--verbose", action="count", default=0, help="also print the rating")
    ap.add_argument("--difficulty", action="store_true",
                    help="also print the difficulty as level packs score it")
    ap.add_argument("--backend", choices=("auto", "builtin"), default="auto",
                    help="SAT solver for --difficulty")
    args = ap.parse_args(argv)
    if args.max == 0:
        ap.error("-m must be at least 1, or -1 for all")

    try:
        if args.generate:
            w, h = args.generate
            if w != h:
                ap.error("Star Battle grids are square")
            puzzle = generate_starbattle(random.Random(args.seed), w, args.stars)
            print(f"Puzzle: -g {_quoted(puzzle.to_text())} --stars {args.stars}")
        else:
            puzzle = StarBattle.from_text(args.grid, args.stars)
    except (RuntimeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(puzzle.render(color=args.color))
    print()
    limit = None if args.max < 0 else args.max
    n = 0
    for n, sol in enumerate(puzzle.solutions(limit), 1):
        print(f"Solution {n}:")
        print(puzzle.render(sol, color=args.color))
        print()
    if n == 0:
        print("No solution.")
    if args.verbose or args.generate:
        _print_rating(puzzle.rate())
    if args.difficulty and n:
        _print_difficulty(puzzle, args.backend)
    return 0 if n else 1


def pack_main(argv: list[str] | None = None, prog: str | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog=prog, description="Write a level pack: unique puzzles, easiest first, each with "
                               "its solution and a proof. Much faster with python-sat.")
    ap.add_argument("type", choices=pack.TYPES)
    ap.add_argument("--sizes", type=_size, nargs="+", required=True, metavar="WxH")
    ap.add_argument("--count", type=int, default=10, help="puzzles of each size")
    ap.add_argument("--seed", type=int, required=True,
                    help="the same seed and options give the same file")
    ap.add_argument("-o", "--output", required=True, help="file to write")
    ap.add_argument("--pairs", type=int, help="numberlink: pairs (default: about the side)")
    ap.add_argument("--holes", type=int, help="tiling: holes (default: about 1 cell in 7)")
    ap.add_argument("--pentominoes", action="store_true", help="tiling: 5-cell pieces")
    ap.add_argument("--stars", type=int, help="starbattle: stars a row (default: 1)")
    args = ap.parse_args(argv)
    if not numberlink_sat.available():
        print("python-sat is not installed: using the built-in solver, which is slower and "
              "rates puzzles differently", file=sys.stderr)
    folder = os.path.dirname(os.path.abspath(args.output))
    if not os.path.isdir(folder) or os.path.isdir(args.output):
        ap.error(f"cannot write {args.output}")          # before the slow part
    try:
        made = pack.build(args.type, args.sizes, args.count, args.seed, pairs=args.pairs,
                          holes=args.holes, pentominoes=args.pentominoes, stars=args.stars,
                          progress=lambda line: print(line, file=sys.stderr, flush=True))
    except (RuntimeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    try:
        with open(args.output, "w", encoding="utf-8", newline="\n") as out:
            out.write(pack.dumps(made))
    except OSError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(f"Wrote {len(made['levels'])} levels to {args.output}")
    return 0


def check_pack_main(argv: list[str] | None = None, prog: str | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog=prog, description="Check every solution and uniqueness proof in a level pack.")
    ap.add_argument("file")
    args = ap.parse_args(argv)
    try:
        with open(args.file, encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, ValueError, RecursionError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    problems = pack.verify(loaded)
    for problem in problems:
        print(problem)
    if not problems:
        print(f"{len(loaded['levels'])} levels: every solution valid and proved unique")
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    commands = {"numberlink": numberlink_main, "flow": numberlink_main, "tiling": tiling_main,
                "starbattle": starbattle_main, "pack": pack_main, "check-pack": check_pack_main}
    if not argv or argv[0] not in commands:
        print(__doc__)
        return 2
    return commands[argv[0]](argv[1:], prog=f"puzzlesolvers {argv[0]}")

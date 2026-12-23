"""Time the generators: unique puzzles of each size, one per seed.

    python tools/bench_generate.py --sizes 10 12 14 --seeds 30
    python tools/bench_generate.py --stars 1 --sizes 8 10 12    # Star Battle
"""

from __future__ import annotations

import argparse
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from puzzlesolvers import numberlink, numberlink_sat, starbattle  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sizes", type=int, nargs="+", default=[10, 12, 14])
    ap.add_argument("--seeds", type=int, default=30, help="seeds 0 .. N-1")
    ap.add_argument("--no-sat", action="store_true",
                    help="time it as if python-sat were not installed")
    ap.add_argument("--stars", type=int, help="time Star Battle with this many stars a row")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    if args.stars is not None:
        return star_battle(args)
    if args.no_sat:
        numberlink_sat._Solver = None
    engine = "SAT" if numberlink_sat.available() else "built-in SAT solver"
    print(f"Python {sys.version.split()[0]}, uniqueness test: {engine}, "
          f"seeds 0-{args.seeds - 1}")
    print("size    median s   worst s   pairs")
    for size in args.sizes:
        times, pairs = [], []
        for seed in range(args.seeds):
            start = time.perf_counter()
            puzzle = numberlink.generate(random.Random(seed), size, size, size)
            times.append(time.perf_counter() - start)
            pairs.append(len(puzzle.pairs))
            if args.verbose:
                print(f"  {size} seed {seed}: {times[-1]:.2f} s {puzzle.to_text()}", flush=True)
        print(f"{size}x{size:<4} {statistics.median(times):9.2f} {max(times):9.2f}"
              f"   {min(pairs)}-{max(pairs)}", flush=True)
    return 0


def star_battle(args) -> int:
    print(f"Python {sys.version.split()[0]}, Star Battle, {args.stars} a row, "
          f"seeds 0-{args.seeds - 1}")
    print("size    median s   worst s")
    for size in args.sizes:
        times = []
        for seed in range(args.seeds):
            start = time.perf_counter()
            puzzle = starbattle.generate(random.Random(seed), size, args.stars)
            times.append(time.perf_counter() - start)
            if args.verbose:
                print(f"  {size} seed {seed}: {times[-1]:.2f} s {puzzle.to_text()}", flush=True)
        print(f"{size}x{size:<4} {statistics.median(times):9.2f} {max(times):9.2f}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

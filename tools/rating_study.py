"""Does a difficulty measure order large Numberlink puzzles sensibly?

    python tools/rating_study.py --sizes 6 8 10 12 14 --count 60

Nothing here knows how hard people find a puzzle. It tests something a
difficulty measure must have to be any use: turning a puzzle round, mirroring
it and renaming its letters gives the same puzzle, so it should keep its place
in the ordering. For each measure the table gives the rank correlation between
the measure of a puzzle and of its disguised copy (1.00: same order; 0: the
order is noise).
"""

from __future__ import annotations

import argparse
import math
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from puzzlesolvers import (Numberlink, SearchBudgetExceeded, SearchStats, deduce,  # noqa: E402
                           difficulty, numberlink_sat, pack)
from puzzlesolvers.numberlink import generate  # noqa: E402

PAIRS = {6: 6, 7: 7, 8: 8, 9: 9}


def disguise(p: Numberlink, rng: random.Random, turn: int | None = None) -> Numberlink:
    """The same puzzle rotated or mirrored, letters renamed and reordered."""
    if turn is None:
        turn = rng.randrange(1, 8)                 # never the identity
    w, h = p.width, p.height

    def move(c):
        x, y = c
        if turn & 1:
            x = w - 1 - x
        if turn & 2:
            y = h - 1 - y
        return (y, x) if turn & 4 else (x, y)

    labels = list(p.pairs)
    rng.shuffle(labels)
    pairs = {}
    for k, old in enumerate(labels):
        ends = [move(c) for c in p.pairs[old]]
        rng.shuffle(ends)
        pairs[f"L{chr(65 + k)}"] = tuple(ends)
    size = (h, w) if turn & 4 else (w, h)
    return Numberlink(*size, pairs, {move(c) for c in p.walls}, p.fill)


def search_score(p: Numberlink, budget: int):
    """The score Numberlink.rate() gives, or None if it needs over ``budget``."""
    stats = SearchStats(max_nodes=budget)
    try:
        for _ in p.solutions(2, stats, backend="search"):
            pass
    except SearchBudgetExceeded:
        return None
    return math.log2(1 + stats.nodes) + 2 * stats.max_guess_depth


def sat_conflicts(p: Numberlink):
    stats = SearchStats()
    for _ in p.solutions(2, stats, backend="sat"):
        pass
    return stats.guesses


def look(p: Numberlink):
    return deduce.solve(p.logic_model(), limit=2, branch=False)


def ranks(values):
    order = sorted(range(len(values)), key=values.__getitem__)
    out = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in order[i:j + 1]:
            out[k] = (i + j) / 2
        i = j + 1
    return out


def spearman(a, b):
    if len(a) < 3:
        return float("nan")
    x, y = ranks(a), ranks(b)
    mx, my = sum(x) / len(x), sum(y) / len(y)
    top = sum((i - mx) * (j - my) for i, j in zip(x, y))
    bottom = math.sqrt(sum((i - mx) ** 2 for i in x) * sum((j - my) ** 2 for j in y))
    return top / bottom if bottom else float("nan")


MEASURES = {
    "search score (rate)": None,
    "SAT conflicts": lambda p, r: sat_conflicts(p),
    "look-ahead rounds": lambda p, r: r.rounds,
    "look-ahead deductions": lambda p, r: r.deductions,
    "look-ahead effort": lambda p, r: r.effort,
    "left undecided": lambda p, r: r.undecided / max(1, len(p.edges())),
}


def reference_study(sizes, count: int) -> None:
    """How well does one measurement predict an averaged one?

    The reference is the mean of log2(1 + SAT conflicts) over all eight ways
    of turning a puzzle. "self" is the correlation between the means of two
    halves of those eight: how repeatable the reference itself is.
    """
    print("rank correlation with the mean SAT effort over 8 orientations")
    print("size    self  | 1 SAT  search  effort  rounds  undecided  stuck+undecided")
    for size in sizes:
        rng = random.Random(size)
        half_a, half_b, ref = [], [], []
        cols = [[], [], [], [], [], []]
        for seed in range(count):
            p = generate(random.Random(seed), size, size, PAIRS.get(size, size))
            logs = [math.log2(1 + sat_conflicts(disguise(p, rng, t))) for t in range(8)]
            half_a.append(sum(logs[0::2]))
            half_b.append(sum(logs[1::2]))
            ref.append(sum(logs))
            r = look(disguise(p, rng))
            score = search_score(p, 100_000) if size <= 10 else None
            values = (sat_conflicts(disguise(p, rng)), 0 if score is None else score,
                      r.effort, r.rounds, r.undecided,
                      r.undecided * 1000 + r.effort if r.undecided else r.effort / 1000)
            for col, value in zip(cols, values):
                col.append(value)
        out = [spearman(c, ref) for c in cols]
        if size > 10:
            out[1] = float("nan")
        print(f"{size}x{size:<4} {spearman(half_a, half_b):6.2f} |" +
              "".join(f"{v:7.2f}" for v in out[:4]) + f"{out[4]:9.2f}{out[5]:13.2f}",
              flush=True)


OTHER_ENGINES = ("cadical195", "glucose4", "minisat22")


def score_with(p, engine: str) -> float:
    """The pack score with another SAT engine doing the counting."""
    usual, numberlink_sat.ENGINE = numberlink_sat.ENGINE, engine
    try:
        counts = [difficulty.conflicts(difficulty.orientation(p, k)) for k in range(8)]
    finally:
        numberlink_sat.ENGINE = usual
    return sum(math.log2(1 + c) for c in counts) / 8


def engines_study(kind: str, sizes, count: int) -> None:
    """Do other SAT engines put the same puzzles in the same order?

    Unlike the repeatability figures, this is not true by construction: each
    engine searches in its own way.
    """
    print(f"{kind}: rank correlation of the score from {numberlink_sat.ENGINE} with the "
          "same score from other engines")
    print("size    " + "".join(f"{e:>12}" for e in OTHER_ENGINES))
    for size in sizes:
        puzzles = []
        for seed in range(count):
            rng = random.Random(seed)
            if kind == "numberlink":
                puzzles.append(generate(rng, size, size, PAIRS.get(size, size)))
            else:
                spec = pack._make_tiling(rng, size, size, None, False)
                puzzles.append(pack.load_puzzle(kind, spec))
        usual = [score_with(p, numberlink_sat.ENGINE) for p in puzzles]
        print(f"{size}x{size:<4}  " + "".join(
            f"{spearman(usual, [score_with(p, e) for p in puzzles]):12.2f}"
            for e in OTHER_ENGINES), flush=True)


def growth_study(sizes, count: int) -> None:
    """How the score and the time to work it out grow with size."""
    print("size    median  middle half    stuck  seconds to rate: median / worst")
    for size in sizes:
        scores, times, stuck = [], [], 0
        for seed in range(count):
            p = generate(random.Random(seed), size, size, PAIRS.get(size, size))
            start = time.perf_counter()
            rating = difficulty.rate(p)
            times.append(time.perf_counter() - start)
            scores.append(rating["score"])
            stuck += rating["lookahead"]["undecided"] > 0
        low, middle, high = statistics.quantiles(scores, n=4)
        print(f"{size}x{size:<4} {middle:6.2f}  {low:5.2f} - {high:5.2f}  {100 * stuck / count:4.0f}%  "
              f"{statistics.median(times):.2f} / {max(times):.2f}", flush=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sizes", type=int, nargs="+", default=[6, 8, 10, 12, 14])
    ap.add_argument("--count", type=int, default=60, help="puzzles per size")
    ap.add_argument("--budget", type=int, default=100_000, help="search node budget")
    ap.add_argument("--reference", action="store_true",
                    help="compare measures with the 8-orientation SAT mean instead")
    ap.add_argument("--engines", choices=pack.TYPES,
                    help="compare the score across SAT engines instead")
    ap.add_argument("--growth", action="store_true",
                    help="show how the score grows with size instead")
    args = ap.parse_args(argv)
    if args.engines:
        engines_study(args.engines, args.sizes, args.count)
        return 0
    if args.growth:
        growth_study(args.sizes, args.count)
        return 0
    if args.reference:
        reference_study(args.sizes, args.count)
        return 0
    for size in args.sizes:
        rng = random.Random(size)
        values = {name: ([], []) for name in MEASURES}
        over = either = 0
        stuck = look_seconds = 0
        for seed in range(args.count):
            p = generate(random.Random(seed), size, size, PAIRS.get(size, size))
            q = disguise(p, rng)
            a, b = search_score(p, args.budget), search_score(q, args.budget)
            over += a is None
            either += a is None or b is None
            worst = math.log2(args.budget) + 100    # over budget: hardest
            values["search score (rate)"][0].append(worst if a is None else a)
            values["search score (rate)"][1].append(worst if b is None else b)
            start = time.perf_counter()
            rp = look(p)
            look_seconds += time.perf_counter() - start
            rq = look(q)
            stuck += rp.undecided > 0
            for name, measure in MEASURES.items():
                if measure:
                    values[name][0].append(measure(p, rp))
                    values[name][1].append(measure(q, rq))
        print(f"\n{size}x{size}: {args.count} puzzles; search over {args.budget} nodes: {over} "
              f"(either copy: {either}); look-ahead alone stuck on {stuck}; "
              f"look-ahead {look_seconds / args.count:.2f} s each")
        print("  measure                 same order?  agreement with: " +
              "search   SAT   rounds")
        for name, (a, b) in values.items():
            others = "".join(f"{spearman(a, values[o][0]):7.2f}" for o in
                             ("search score (rate)", "SAT conflicts", "look-ahead rounds"))
            print(f"  {name:24} {spearman(a, b):6.2f}                  {others}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

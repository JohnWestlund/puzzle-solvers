"""Cross-check the Numberlink backends on random puzzles up to 8x8.

    python tools/crosscheck.py --count 6000 --seed 1

For every puzzle both backends answer "how many solutions, counting to 2"
(which settles solvable and unique) and every solution either one returns is
checked against the rules. Nothing is skipped or given a search budget: a
puzzle that is slow is waited for, and any disagreement is printed with the
puzzle and makes the exit status 1.

Both backends share one shortcut, ``Numberlink.parity_ok``. Whenever it says a
puzzle is unsolvable, the SAT model is also run without it and must agree.
"""

from __future__ import annotations

import argparse
import random
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from puzzlesolvers import Numberlink, numberlink, numberlink_sat  # noqa: E402

KINDS = ("scattered", "cover", "moved", "swapped")


def puzzle(rng: random.Random, kind: str) -> Numberlink | None:
    """One random puzzle of up to 8x8, or None if this draw built nothing.

    scattered  endpoints and walls dropped anywhere (mostly unsolvable)
    cover      cut from a random path cover (solvable, often not unique)
    moved      a cover puzzle with one endpoint moved (near miss)
    swapped    a cover puzzle with two endpoints exchanged (near miss)
    """
    w, h = rng.randint(2, 8), rng.randint(2, 8)
    cells = [(x, y) for y in range(h) for x in range(w)]
    walls = set(rng.sample(cells, rng.choice([0, 0, 0, 1, 2, 3]) if len(cells) > 8 else 0))
    free = [c for c in cells if c not in walls]
    fill = rng.random() < 0.85
    if kind == "scattered":
        k = rng.randint(1, min(8, len(free) // 2))
        rng.shuffle(free)
        pairs = {"ABCDEFGH"[i]: (free[2 * i], free[2 * i + 1]) for i in range(k)}
        return Numberlink(w, h, pairs, walls, fill)
    k = max(1, min(len(free) // 3, rng.randint(max(1, w - 2), w + 2)))
    cover = numberlink.random_cover(rng, w, h, k, walls, min_len=2, max_tries=20, slack=3)
    if cover is None:
        return None
    pairs = {numberlink._label(i): [p[0], p[-1]] for i, p in enumerate(cover)}
    labels = list(pairs)
    if kind == "moved":
        taken = {c for ends in pairs.values() for c in ends}
        spare = [c for c in free if c not in taken]
        if not spare:
            return None
        pairs[rng.choice(labels)][rng.randrange(2)] = rng.choice(spare)
    elif kind == "swapped":
        if len(labels) < 2:
            return None
        a, b = rng.sample(labels, 2)
        i, j = rng.randrange(2), rng.randrange(2)
        pairs[a][i], pairs[b][j] = pairs[b][j], pairs[a][i]
    return Numberlink(w, h, {k: tuple(v) for k, v in pairs.items()}, walls, fill)


def puzzles(count: int, seed: int):
    """``count`` puzzles, the kinds in turn; the same seed gives the same list."""
    rng = random.Random(seed)
    made = 0
    while made < count:
        kind = KINDS[made % len(KINDS)]
        p = puzzle(rng, kind)
        if p is not None:
            made += 1
            yield kind, p


def answer(p: Numberlink, backend: str) -> tuple[int, list[str]]:
    sols = list(p.solutions(2, backend=backend))
    problems = [f"{backend}: {msg}" for s in sols for msg in p.check(s)]
    if len({repr(sorted(s.items())) for s in sols}) != len(sols):
        problems.append(f"{backend}: the same solution twice")
    return len(sols), problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--count", type=int, default=6000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--progress", type=int, default=500)
    args = ap.parse_args(argv)
    if not numberlink_sat.available():
        ap.error("needs python-sat: pip install python-sat")

    outcomes: Counter = Counter()
    seconds: Counter = Counter()
    slowest: Counter = Counter()
    sizes: Counter = Counter()
    bad = 0
    for n, (kind, p) in enumerate(puzzles(args.count, args.seed), 1):
        results = {}
        for backend in ("sat", "search"):
            start = time.perf_counter()
            results[backend] = answer(p, backend)
            spent = time.perf_counter() - start
            seconds[backend] += spent
            slowest[backend] = max(slowest[backend], spent)
        (a, a_bad), (b, b_bad) = results["sat"], results["search"]
        if not p.parity_ok():
            outcomes["parity"] += 1
            if next(numberlink_sat.solutions(p, 1, shortcut=False), None) is not None:
                a_bad = a_bad + ["parity_ok() rejects a puzzle that has a solution"]
        if a != b or a_bad or b_bad:
            bad += 1
            print(f"MISMATCH #{n} {kind} {p.width}x{p.height} fill={p.fill} "
                  f"{p.to_text()!r}: sat {a} search {b} {a_bad + b_bad}", flush=True)
        outcomes[kind, ("unsolvable", "unique", "several")[b]] += 1
        sizes[max(p.width, p.height)] += 1
        if args.progress and n % args.progress == 0:
            print(f"... {n} checked, {bad} mismatches", flush=True)

    print(f"seed {args.seed}: {args.count} puzzles, {bad} mismatches")
    for kind in KINDS:
        row = {o: outcomes[kind, o] for o in ("unsolvable", "unique", "several")}
        print(f"  {kind:10} " + "  ".join(f"{o} {c}" for o, c in row.items()))
    total = {o: sum(outcomes[k, o] for k in KINDS) for o in ("unsolvable", "unique", "several")}
    print("  all        " + "  ".join(f"{o} {c}" for o, c in total.items()))
    print(f"  decided by parity, confirmed by the raw SAT model: {outcomes['parity']}")
    print("  longest side: " + "  ".join(f"{s}:{sizes[s]}" for s in sorted(sizes)))
    for backend in ("sat", "search"):
        print(f"  {backend:6} total {seconds[backend]:.1f} s, slowest {slowest[backend]:.2f} s")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

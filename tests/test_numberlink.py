import random

import pytest

from puzzlesolvers import Numberlink, ramp
from puzzlesolvers.numberlink import generate


def brute_colorings(p: Numberlink):
    """Every full-cover colouring, by plain depth-first search (reference)."""
    labels = list(p.pairs)
    occ = {c: "#" for c in p.walls}
    for k, (a, b) in p.pairs.items():
        occ[a] = occ[b] = k
    found = set()

    def grow(i, cur):
        label = labels[i]
        end = p.pairs[label][1]
        x, y = cur
        for nb in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if not (0 <= nb[0] < p.width and 0 <= nb[1] < p.height):
                continue
            if nb == end:
                if i + 1 == len(labels):
                    if len(occ) == p.width * p.height:
                        found.add(frozenset(occ.items()))
                else:
                    grow(i + 1, p.pairs[labels[i + 1]][0])
            elif nb not in occ:
                occ[nb] = label
                grow(i, nb)
                del occ[nb]

    grow(0, p.pairs[labels[0]][0])
    return found


def colorings(p, sols):
    out = set()
    for s in sols:
        occ = {c: "#" for c in p.walls}
        for label, path in s.items():
            for c in path:
                occ[c] = label
        out.add(frozenset(occ.items()))
    return out


def test_regression_edge_pair_need_not_hug_the_edge():
    # connections.py reported "no solution" here; there are four.
    p = Numberlink.from_text("1,1,B,1.1,1,1,1.1,1,1,B.A,1,1,A")
    sols = list(p.solutions())
    assert len(sols) == 4 and all(p.check(s) == [] for s in sols)


def test_fuzz_against_brute_force():
    rng = random.Random(5)
    for _ in range(400):
        w, h = rng.randint(2, 5), rng.randint(2, 4)
        cells = [(x, y) for x in range(w) for y in range(h)]
        rng.shuffle(cells)
        k = rng.randint(1, 3)
        if 2 * k > len(cells):
            continue
        pairs = {"ABC"[i]: (cells[2 * i], cells[2 * i + 1]) for i in range(k)}
        walls = set(cells[2 * k:2 * k + rng.randint(0, 2)])
        p = Numberlink(w, h, pairs, walls)
        sols = list(p.solutions())
        assert all(p.check(s) == [] for s in sols)
        assert colorings(p, sols) == brute_colorings(p), p.to_text()


def snake_puzzle(w, h, k, seed):
    """Solvable by construction: a boustrophedon cut into k pieces."""
    rng = random.Random(seed)
    order = [(x if y % 2 == 0 else w - 1 - x, y) for y in range(h) for x in range(w)]
    while True:
        cuts = sorted(rng.sample(range(3, len(order) - 2), k - 1))
        bounds = [0] + cuts + [len(order)]
        if all(b - a >= 3 for a, b in zip(bounds, bounds[1:])):
            break
    segs = [order[a:b] for a, b in zip(bounds, bounds[1:])]
    return Numberlink(w, h, {chr(65 + i): (s[0], s[-1]) for i, s in enumerate(segs)})


@pytest.mark.parametrize("w,k,seed", [(5, 4, 0), (6, 5, 1), (7, 6, 2), (8, 7, 0), (9, 8, 1)])
def test_constructed_puzzles_solve(w, k, seed):
    p = snake_puzzle(w, w, k, seed)
    sol = p.solve()
    assert sol is not None and p.check(sol) == []


def test_unsolvable_and_no_fill():
    p = Numberlink.from_text("A,B.B,A")
    assert p.solve() is None
    assert Numberlink.from_text("A,1,A.2,1", fill=False).count(None) >= 1


def test_text_errors():
    with pytest.raises(ValueError):
        Numberlink.from_text("A,1,A,A")
    with pytest.raises(ValueError):
        Numberlink.from_text("A,2")


def test_check_catches_bad_paths():
    p = Numberlink.from_text("A,A")
    assert p.check({"A": [(0, 0), (1, 0)]}) == []
    assert p.check({"A": [(0, 0)]})
    assert p.check({"A": [(0, 0), (2, 0), (1, 0)]})


@pytest.mark.parametrize("seed", range(4))
def test_generator_unique_and_deterministic(seed):
    a = generate(random.Random(seed), 7, 7, 7)
    b = generate(random.Random(seed), 7, 7, 7)
    assert a.to_text() == b.to_text()
    assert a.count(limit=2) == 1
    assert a.check(a.solve()) == []


def test_ramp_orders_by_score():
    puzzles = [generate(random.Random(s), 6, 6, 6) for s in range(6)]
    scores = [p.rate().score for p in ramp(puzzles)]
    assert scores == sorted(scores)

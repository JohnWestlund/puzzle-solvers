"""Unique puzzles above 9x9, and the deduction engine that can check them."""

import os
import random
import subprocess
import sys
from pathlib import Path

import pytest

from puzzlesolvers import Numberlink, numberlink_sat
from puzzlesolvers.numberlink import generate, mixed_cover
from test_numberlink import brute_colorings, colorings

ROOT = Path(__file__).resolve().parent.parent
needs_sat = pytest.mark.skipif(not numberlink_sat.available(), reason="python-sat not installed")


@pytest.mark.parametrize("seed", range(5))
def test_mixed_cover_partitions_the_open_cells(seed):
    walls = {(0, 0), (5, 5), (6, 5)}
    paths = mixed_cover(random.Random(seed), 11, 10, 11, walls)
    cells = [c for p in paths for c in p]
    assert len(cells) == len(set(cells)) == 110 - len(walls)
    assert not walls & set(cells)
    assert 11 <= len(paths) <= 13
    for path in paths:
        assert len(path) >= 3
        for i, (x, y) in enumerate(path):
            near = [j for j, (a, b) in enumerate(path) if abs(a - x) + abs(b - y) == 1]
            assert all(abs(i - j) == 1 for j in near)      # never beside itself


@pytest.mark.parametrize("size", [10, pytest.param(12, marks=needs_sat),
                                  pytest.param(14, marks=needs_sat)])
@pytest.mark.parametrize("seed", range(3))
def test_large_puzzles_are_unique_and_repeatable(size, seed):
    a = generate(random.Random(seed), size, size, size)
    b = generate(random.Random(seed), size, size, size)
    assert a.to_text() == b.to_text()
    assert (a.width, a.height) == (size, size)
    assert size <= len(a.pairs) <= size + 2
    solution = a.solve()
    assert a.check(solution) == []
    if size > 10:
        return
    result = a.deduce()                     # a second, independent solver
    assert len(result.solutions) == 1
    assert a.paths(result.solutions[0]).keys() == solution.keys()
    assert a.check_proof(solution, result.tree) == []


@needs_sat
@pytest.mark.parametrize("size", [8, 10])
def test_generator_does_not_depend_on_python_sat(size, monkeypatch):
    with_sat = generate(random.Random(4), size, size, size).to_text()
    monkeypatch.setattr(numberlink_sat, "_Solver", None)
    assert generate(random.Random(4), size, size, size).to_text() == with_sat


@needs_sat
def test_generator_does_not_depend_on_hash_seed():
    code = ("import random; from puzzlesolvers import numberlink as n\n"
            "print(n.generate(random.Random(7), 12, 12, 12).to_text())")
    out = {subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                          env={**os.environ, "PYTHONHASHSEED": h}, check=True).stdout
           for h in ("1", "2")}
    assert len(out) == 1


def test_without_python_sat_large_unique_puzzles_say_why(monkeypatch):
    monkeypatch.setattr(numberlink_sat, "_Solver", None)
    with pytest.raises(ImportError, match="python-sat"):
        generate(random.Random(0), 12, 12, 12)
    assert generate(random.Random(0), 12, 12, 12, unique=False).width == 12


def test_deduction_matches_brute_force():
    rng = random.Random(41)
    for _ in range(400):
        w, h = rng.randint(2, 5), rng.randint(2, 4)
        cells = [(x, y) for x in range(w) for y in range(h)]
        rng.shuffle(cells)
        k = rng.randint(1, 3)
        if 2 * k > len(cells):
            continue
        pairs = {"ABC"[i]: (cells[2 * i], cells[2 * i + 1]) for i in range(k)}
        p = Numberlink(w, h, pairs, set(cells[2 * k:2 * k + rng.randint(0, 3)]))
        result = p.deduce(limit=1000)
        found = [p.paths(s) for s in result.solutions]
        assert all(p.check(s) == [] for s in found), p.to_text()
        assert colorings(p, found) == brute_colorings(p), p.to_text()


def test_a_wrong_proof_is_rejected():
    p = generate(random.Random(0), 10, 10, 10)
    result = p.deduce()
    assert result.rounds > 2                    # otherwise an empty proof is fine
    solution = p.paths(result.solutions[0])
    assert p.check_proof(solution, result.tree) == []
    assert p.check_proof(solution, {"rounds": [], "end": "solved"})
    assert p.check_proof(solution, {"rounds": [], "end": "contradiction"})
    forged = {"rounds": [[-v for v in range(1, len(p.edges()) + 1)]], "end": "contradiction"}
    assert p.check_proof(solution, forged)


def test_proof_cannot_hide_a_second_solution():
    p = Numberlink.from_text("A,2,B.4.A,2,B")           # four solutions
    result = p.deduce(limit=10)
    assert len(result.solutions) == 4
    solution = p.paths(result.solutions[0])
    assert any("4 solutions" in msg for msg in p.check_proof(solution, result.tree))

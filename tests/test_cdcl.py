"""The built-in SAT solver, and the answers it gives where python-sat is absent."""

import json
import random
import subprocess
import sys
from itertools import product
from pathlib import Path

import pytest

from puzzlesolvers import Numberlink, cdcl, difficulty, numberlink_sat, rup, webapi
from puzzlesolvers.core import SearchBudgetExceeded, SearchStats
from puzzlesolvers.numberlink import generate

ROOT = Path(__file__).resolve().parent.parent


def models(clauses, n):
    """By trying everything: the reference."""
    return [values for values in product((False, True), repeat=n)
            if all(any((x > 0) == values[abs(x) - 1] for x in c) for c in clauses)]


def random_clauses(rng, n, m, longest):
    return [[rng.choice((1, -1)) * rng.randint(1, n) for _ in range(rng.randint(1, longest))]
            for _ in range(m)]


@pytest.mark.parametrize("seed", range(4))
def test_finds_exactly_the_models_there_are(seed):
    rng = random.Random(seed)
    for _ in range(300):
        n = rng.randint(1, 8)
        clauses = random_clauses(rng, n, rng.randint(1, 4 * n), rng.choice((2, 3, 4)))
        clauses.append([n, -n])                     # so that the last variable exists
        want = models(clauses, n)
        solver = cdcl.Solver(clauses)
        found = []
        while solver.solve():
            model = solver.get_model()
            found.append(tuple(x > 0 for x in model))
            solver.add_clause([-x for x in model])
        assert sorted(found) == sorted(want), clauses


def pigeons(n):
    """n + 1 pigeons in n holes: unsatisfiable, and hard enough to conflict often."""
    var = lambda p, h: p * n + h + 1                # noqa: E731
    clauses = [[var(p, h) for h in range(n)] for p in range(n + 1)]
    clauses += [[-var(p, h), -var(q, h)] for h in range(n) for q in range(n + 1) for p in range(q)]
    return clauses


def test_long_runs_restart_forget_and_stay_right(monkeypatch):
    monkeypatch.setattr(cdcl, "_KEEP", 50)          # forget early and often
    solver = cdcl.Solver(pigeons(7))
    assert solver.solve() is False
    stats = solver.accum_stats()
    assert stats["conflicts"] > 500 and stats["restarts"] > 3
    assert solver.solve() is False and solver.get_model() is None


def test_conflict_budget():
    solver = cdcl.Solver(pigeons(7))
    solver.conf_budget(100)
    assert solver.solve_limited() is None
    assert solver.accum_stats()["conflicts"] == 100
    solver.conf_budget(10**9)
    assert solver.solve_limited() is False


def test_empty_and_contradictory_input():
    assert cdcl.Solver().solve() is True
    assert cdcl.Solver([[]]).solve() is False
    assert cdcl.Solver([[1], [-1]]).solve() is False
    with pytest.raises(ValueError):
        cdcl.Solver([[0]])


def random_puzzles(seed, count):
    rng = random.Random(seed)
    for _ in range(count):
        w, h = rng.randint(2, 6), rng.randint(2, 6)
        cells = [(x, y) for y in range(h) for x in range(w)]
        rng.shuffle(cells)
        walls = cells[:rng.choice((0, 0, 0, 1, 2))]
        rest = cells[len(walls):]
        pairs = rng.randint(1, max(1, min(5, len(rest) // 2)))
        if len(rest) < 2 * pairs:
            continue
        yield Numberlink(w, h, {chr(65 + k): (rest[2 * k], rest[2 * k + 1]) for k in range(pairs)},
                         walls, fill=rng.random() < 0.8)


def test_builtin_backend_agrees_with_search():
    seen = set()
    for puzzle in random_puzzles(5, 400):
        mine = list(puzzle.solutions(2, backend="builtin"))
        theirs = list(puzzle.solutions(2, backend="search"))
        assert len(mine) == len(theirs), puzzle.to_text()
        seen.add(len(mine))
        assert all(puzzle.check(s) == [] for s in mine)
        if len(mine) == 1:
            assert mine == theirs
    assert seen == {0, 1, 2}


def test_builtin_backend_on_generated_large_puzzles():
    if not numberlink_sat.available():
        pytest.skip("generating 12x12 needs python-sat")
    for seed in range(4):
        puzzle = generate(random.Random(seed), 12, 12, 13)
        (solution,) = puzzle.solutions(2, backend="builtin")
        assert puzzle.check(solution) == []
        assert [solution] == list(puzzle.solutions(2, backend="sat"))


def test_builtin_backend_budget(monkeypatch):
    # the two paths would have to cross: no answer, and many conflicts to see that
    # once the check that sees it at once is off
    monkeypatch.setattr(Numberlink, "rim_crossing", lambda self: None)
    puzzle = Numberlink.from_text("A,6,B.8.8.8.8.8.8.B,6,A")
    stats = SearchStats(max_nodes=200)
    with pytest.raises(SearchBudgetExceeded):
        list(puzzle.solutions(stats=stats, backend="builtin"))
    assert stats.guesses == 200


def test_builtin_rating_is_the_same_for_all_turns():
    puzzle = Numberlink.from_text("A,4,B.6.2,C,3.3,C,2.6.A,4,B")
    rating = difficulty.rate(puzzle, "builtin")
    for k in range(8):
        assert difficulty.rate(difficulty.orientation(puzzle, k), "builtin") == rating


def test_the_web_interface_without_python_sat():
    """In the browser there may be no python-sat: same answers, same text."""
    requests = [
        {"op": "solve", "type": "numberlink", "grid": "A,3,B.5.A,3,B", "fill": False},
        {"op": "rate", "type": "numberlink", "grid": "A,3,B.5.A,3,B", "fill": False},
        {"op": "solve", "type": "tiling", "board": "4.4", "pieces": ["2.2", "2.2"]},
        {"op": "rate", "type": "tiling", "board": "4.4", "pieces": ["2.2", "2.2"]},
    ]
    code = ("import sys, json; sys.modules['pysat'] = None; sys.modules['pysolvers'] = None\n"
            "from puzzlesolvers import webapi, numberlink_sat\n"
            "assert not numberlink_sat.available()\n"
            "print(json.dumps([webapi.handle(r) for r in json.load(sys.stdin)]))")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                         input=json.dumps([json.dumps(r) for r in requests]))
    assert out.returncode == 0, out.stderr
    replies = [json.loads(r) for r in json.loads(out.stdout)]
    assert all(r["ok"] for r in replies), replies
    for request, reply in zip(requests, replies):
        if request["op"] == "solve":
            here = json.loads(webapi.handle(json.dumps(request)))
            assert reply["status"] == here["status"]
            if reply["status"] == "unique":     # else either solver may show another one
                assert reply["text"] == here["text"]


def test_command_line_builtin_backend():
    def run(backend):
        out = subprocess.run([sys.executable, "-m", "puzzlesolvers", "numberlink", "--backend",
                              backend, "-g", "A,2,B.4.A,2,B", "-m", "-1"], cwd=ROOT,
                             capture_output=True, text=True)
        assert out.returncode == 0, out.stdout + out.stderr
        blocks = out.stdout.split("Solution ")[1:]
        return sorted(block.split("\n", 1)[1].strip() for block in blocks)

    assert run("builtin") == run("search") and len(run("builtin")) == 4


def test_builtin_proofs_pass_the_checker():
    rng = random.Random(17)
    refuted = 0
    for _ in range(3000):
        variables = rng.randint(1, 9)
        clauses = [[rng.choice((1, -1)) * rng.randint(1, variables) for _ in range(rng.randint(1, 3))]
                   for _ in range(rng.randint(1, 40))]
        solver = cdcl.Solver(bootstrap_with=clauses, with_proof=True)
        if solver.solve():
            continue
        steps = [[int(x) for x in line.split()[:-1]] for line in solver.get_proof()]
        assert steps[-1] == []
        rup.check(clauses, steps)                  # raises unless every step follows
        refuted += 1
    assert refuted > 500
    assert cdcl.Solver([[1]]).get_proof() is None

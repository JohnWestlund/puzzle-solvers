"""Proofs, difficulty and level packs."""

import copy
import json
import os
import random
import subprocess
import sys
from itertools import product
from pathlib import Path

import pytest

from puzzlesolvers import (Numberlink, Tiling, certify, deduce, difficulty, numberlink_sat, pack,
                           rup, starbattle, tiling)
from puzzlesolvers.cnf import CNF
from puzzlesolvers.numberlink import generate

ROOT = Path(__file__).resolve().parent.parent
needs_sat = pytest.mark.skipif(not numberlink_sat.available(), reason="python-sat not installed")


def satisfiable(clauses, n):
    """By trying everything: the reference for the small tests below."""
    return any(all(any((lit > 0) == values[abs(lit) - 1] for lit in c) for c in clauses)
               for values in product((False, True), repeat=n))


@pytest.mark.parametrize("n", range(1, 7))
def test_cnf_count_allows_exactly_the_right_choices(n):
    for low, high in product(range(n + 2), range(n + 2)):
        formula = CNF(n)
        formula.count(list(range(1, n + 1)), low, high)
        for values in product((False, True), repeat=n):
            units = [[v if t else -v] for v, t in enumerate(values, 1)]
            d = rup._Database()
            for clause in formula.clauses + units:
                d.add(clause)
            # the counter variables follow by propagation alone
            assert (d.refute([]) is None) == (low <= sum(values) <= high), (n, low, high, values)


def test_rup_rejects_what_does_not_follow():
    clauses = [[1, 2], [-1, 2], [1, -2], [-1, -2]]
    rup.check(clauses, [[1], []])
    spare = clauses + [[3, 4], [3, -4]]                   # nothing to do with it
    assert rup.trim(spare, [[3], [1], []]) == [[1], []]
    for bad in ([], [[1]], [[]], [[3], []]):
        with pytest.raises(rup.ProofError):
            rup.check(clauses, bad)
    with pytest.raises(rup.ProofError):
        rup.check([[1, 2]], [[1], []])


def test_rup_never_refutes_a_satisfiable_formula():
    rng = random.Random(3)
    for _ in range(400):
        clauses = [[rng.choice((1, -1)) * rng.randint(1, 5) for _ in range(rng.randint(1, 3))]
                   for _ in range(rng.randint(1, 12))]
        junk = [[rng.choice((1, -1)) * rng.randint(1, 5) for _ in range(rng.randint(0, 2))]
                for _ in range(6)] + [[]]
        try:
            rup.check(clauses, junk)
        except rup.ProofError:
            continue
        assert not satisfiable(clauses, 5), (clauses, junk)


@needs_sat
@pytest.mark.parametrize("seed", range(3))
def test_certificate_for_a_large_puzzle(seed):
    p = generate(random.Random(seed), 12, 12, 12)
    solution = p.solve()
    certificate = certify.prove(p, solution)
    assert certify.verify(p, solution, json.loads(json.dumps(certificate))) == []
    for wrong in ({**certificate, "steps": [[]]},
                  {**certificate, "steps": certificate["steps"][:-1]},
                  {**certificate, "encoding": 99},
                  {**certificate, "cuts": [[1]]},
                  {**certificate, "steps": [["x"]]},
                  {}):
        assert certify.verify(p, solution, wrong), wrong
    broken = {k: v[:-1] if k == min(solution) else v for k, v in solution.items()}
    assert certify.verify(p, broken, certificate)


@needs_sat
def test_no_certificate_when_there_are_two_solutions():
    p = Numberlink.from_text("A,2,B.4.A,2,B")
    solutions = list(p.solutions())
    assert len(solutions) == 4
    for s in solutions:
        with pytest.raises(ValueError, match="not unique"):
            certify.prove(p, s)
    t = Tiling.from_text("4.4", ["2", "2", "2", "2"], rotate=True)
    with pytest.raises(ValueError, match="not unique"):
        certify.prove(t, t.solve())


@needs_sat
def test_a_proof_does_not_carry_over_to_another_puzzle():
    a, b = (generate(random.Random(s), 10, 10, 10) for s in (1, 2))
    assert certify.verify(b, b.solve(), certify.prove(a, a.solve()))


def test_loop_cuts_are_checked():
    p = Numberlink.from_text("A,A.3.3")
    model = numberlink_sat.Model(p)
    index = {e: v for v, e in enumerate(model.edges, 1)}
    square = sorted(index[e] for e in [(3, 4), (3, 6), (4, 7), (6, 7)])
    assert certify._loop_problem(model, square) is None
    assert certify._loop_problem(model, square[:3])
    assert certify._loop_problem(model, [])
    assert certify._loop_problem(model, square + square)
    assert certify._loop_problem(model, [0])


def test_tiling_clauses_deduction_and_search_agree():
    rng = random.Random(6)
    domino, bar = frozenset({(0, 0), (1, 0)}), frozenset({(0, 0), (1, 0), (2, 0)})
    shapes = [domino, bar, frozenset({(0, 0)}), tiling.TETROMINOES["T"], tiling.TETROMINOES["L"]]
    for _ in range(200):
        w, h = rng.randint(2, 4), rng.randint(2, 4)
        cells = {(x, y) for x in range(w) for y in range(h)}
        cells -= set(rng.sample(sorted(cells), rng.randint(0, 3)))
        pieces = [tiling.Piece(f"p{k}", rng.choice(shapes), rng.randint(1, 3))
                  for k in range(rng.randint(1, 3))]
        t = Tiling(cells, pieces, rotate=rng.random() < .5, use_all=rng.random() < .5)
        expected = sorted(t.placement_vars(s) for s in t.solutions(20))
        result = deduce.solve(t.logic_model(), limit=20)
        if len(expected) < 20:
            assert sorted(result.solutions) == expected
        if numberlink_sat.available() and len(expected) == 1:
            solution = next(t.solutions(1))
            assert certify.verify(t, solution, certify.prove(t, solution)) == []


@needs_sat
@pytest.mark.parametrize("kind", ["numberlink", "tiling", "starbattle"])
def test_orientations_keep_the_answer_and_the_rating(kind):
    if kind == "numberlink":
        p = generate(random.Random(3), 9, 7, 8)
    elif kind == "starbattle":
        p = starbattle.generate(random.Random(3), 8)
    else:
        p = tiling.generate(random.Random(3), 6, 5, holes=2, unique=True)
    rating = difficulty.rate(p)
    for k in range(8):
        turned = difficulty.orientation(p, k)
        assert turned.count(2) == 1
        assert difficulty.rate(turned) == rating


PACKS = {"numberlink": [(6, 6), (10, 10)], "tiling": [(5, 5), (6, 6)],
         "starbattle": [(6, 6), (8, 8)]}


@pytest.fixture(scope="module", params=sorted(PACKS))
def built(request):
    if not numberlink_sat.available():
        pytest.skip("python-sat not installed")
    return request.param, pack.build(request.param, PACKS[request.param], 3, 5)


def test_pack_is_valid_ordered_and_repeatable(built):
    kind, made = built
    loaded = json.loads(pack.dumps(made))
    assert pack.verify(loaded) == []
    assert len(loaded["levels"]) == 6
    scores = [level["rating"]["score"] for level in loaded["levels"]]
    assert scores == sorted(scores)
    assert pack.dumps(pack.build(kind, PACKS[kind], 3, 5)) == pack.dumps(made)
    assert pack.dumps(pack.build(kind, PACKS[kind], 3, 6)) != pack.dumps(made)
    fewer = pack.build(kind, PACKS[kind], 2, 5)
    assert {json.dumps(x["puzzle"]) for x in fewer["levels"]} <= {
        json.dumps(x["puzzle"]) for x in made["levels"]}


def test_pack_tampering_is_caught(built):
    _, made = built
    swapped = copy.deepcopy(made)
    swapped["levels"][0]["proof"], swapped["levels"][-1]["proof"] = (
        swapped["levels"][-1]["proof"], swapped["levels"][0]["proof"])
    assert pack.verify(swapped)
    reordered = copy.deepcopy(made)
    reordered["levels"].reverse()
    assert any("order" in m for m in pack.verify(reordered))
    assert pack.verify({"format": "other"})
    assert pack.verify({**made, "levels": [{"level": 1}]})


@needs_sat
def test_pack_command_line(tmp_path):
    def run(*args, **env):
        return subprocess.run([sys.executable, "-m", "puzzlesolvers", *args], cwd=ROOT,
                              capture_output=True, text=True, env={**os.environ, **env})

    files = [tmp_path / "a.json", tmp_path / "b.json"]
    for hash_seed, file in zip("12", files):
        out = run("pack", "numberlink", "--sizes", "7x7", "10x10", "--count", "2", "--seed", "9",
                  "-o", str(file), PYTHONHASHSEED=hash_seed)
        assert out.returncode == 0, out.stderr
    assert files[0].read_bytes() == files[1].read_bytes()
    out = run("check-pack", str(files[0]))
    assert out.returncode == 0 and "4 levels" in out.stdout, out.stdout
    files[0].write_text(files[0].read_text().replace('"encoding":1', '"encoding":2'))
    assert run("check-pack", str(files[0])).returncode == 1


@needs_sat
def test_star_battle_pack_options_and_forgeries():
    two = pack.build("starbattle", [(8, 8)], 2, 1, stars=2)
    assert pack.verify(json.loads(pack.dumps(two))) == []
    assert [level["puzzle"]["stars"] for level in two["levels"]] == [2, 2]
    for change in (lambda x: x["puzzle"].update(stars=1),
                   lambda x: x["puzzle"].update(stars="2"),
                   lambda x: x["puzzle"].update(stars=True),
                   lambda x: x["puzzle"].pop("stars"),
                   lambda x: x["puzzle"].update(grid="A,-1.B,B"),
                   lambda x: x["solution"].pop(),
                   lambda x: x["solution"][0].__setitem__(0, 7 - x["solution"][0][0]),
                   lambda x: x.update(solution="stars"),
                   lambda x: x.update(size="9x9")):
        forged = copy.deepcopy(two)
        change(forged["levels"][0])
        assert pack.verify(forged)
    renamed = copy.deepcopy(two)
    twin = copy.deepcopy(renamed["levels"][0])
    twin["puzzle"]["grid"] = twin["puzzle"]["grid"].lower()
    renamed["levels"][1] = dict(twin, level=2)
    assert any("same puzzle" in m for m in pack.verify(renamed))
    for wrong in ({"stars": 0}, {"pairs": 3}, {"holes": 1}, {"pentominoes": True}):
        with pytest.raises(ValueError):
            pack.build("starbattle", [(8, 8)], 1, 1, **wrong)
    with pytest.raises(ValueError):
        pack.build("starbattle", [(8, 6)], 1, 1)
    with pytest.raises(ValueError):
        pack.build("numberlink", [(8, 8)], 1, 1, stars=2)


def test_checking_a_pack_needs_no_extras(tmp_path):
    if not numberlink_sat.available():
        pytest.skip("python-sat not installed to build the pack")
    file = tmp_path / "p.json"
    file.write_text(pack.dumps(pack.build("numberlink", [(8, 8)], 2, 1)))
    stars = tmp_path / "s.json"
    stars.write_text(pack.dumps(pack.build("starbattle", [(8, 8)], 2, 1)))
    code = ("import sys; sys.modules['pysat'] = None; sys.modules['pysolvers'] = None\n"
            "from puzzlesolvers.cli import main\n"
            f"sys.exit(main(['check-pack', {str(file)!r}]) or main(['check-pack', {str(stars)!r}]))")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr


def test_a_solution_must_be_made_of_whole_cells():
    # fractions of a cell are one step apart from their "neighbours" and used to
    # count toward filling the grid
    puzzle = Numberlink(2, 2, {"A": ((0, 0), (1, 0))})
    good = {"A": [(0, 0), (0, 1), (1, 1), (1, 0)]}
    assert puzzle.check(good) == []
    for bad in ([(0, 0), (0, 1), (0, 0, 9), (1, 0)], [(0, 0), (0, 0.5), (1, 0.5), (1, 0)],
                [(0, 0), (0,), (1, 0)], None, "A"):
        assert puzzle.check({"A": bad}), bad
    assert puzzle.check([]) and puzzle.check(None)
    board = Tiling.from_text("2.2", ["2.2"])
    assert board.check([("a", [(0, 0), (1, 0), (0, 1), (1, 1)])]) == []
    for bad in ([("a", [(0.5, 0), (1, 0), (0, 1), (1, 1)])], [("a", [])], [("a",)], [None],
                [("a", [(0, 0), (0, 0), (1, 0), (0, 1), (1, 1)])]):
        assert board.check(bad), bad


def test_a_forged_pack_for_an_unsolvable_puzzle_is_refused():
    forged = json.loads((ROOT / "tests/data/forged_no_solution_pack.json").read_text())
    puzzle = pack.load_puzzle("numberlink", forged["levels"][0]["puzzle"])
    assert list(puzzle.solutions(1, backend="search")) == []
    assert pack.verify(forged)


def test_broken_packs_are_reported_not_crashed_on(built):
    kind, made = built
    for key, value in (("solution", []), ("solution", None), ("solution", "x"),
                       ("solution", {"A": [[]]}), ("solution", [["a", [[0]]]]),
                       ("puzzle", {"grid": 5, "board": None, "pieces": [1]}), ("puzzle", None),
                       ("size", "99x99"), ("size", 7), ("proof", None), ("rating", None)):
        broken = copy.deepcopy(made)
        broken["levels"][0][key] = value
        assert pack.verify(broken), (key, value)
    for change in ({"levels": []}, {"levels": {}}, {"levels": ""}, {"levels": None},
                   {"type": "sudoku", "levels": []}, {"count": 500}, {"sizes": ["14x14"]},
                   {"levels": [made["levels"][0]] * 6}):
        assert pack.verify({**made, **change}), change
    deep = []
    for _ in range(100_000):
        deep = [deep]
    assert pack.verify({**made, "levels": [{"level": 1, "size": "5x5", "puzzle": deep}]})
    assert pack.verify(made) == []


@needs_sat
def test_pack_refuses_options_that_do_nothing(tmp_path):
    for kind, kwargs in (("numberlink", {"holes": 2}), ("numberlink", {"pentominoes": True}),
                         ("numberlink", {"pairs": 0}), ("tiling", {"pairs": 3}),
                         ("tiling", {"holes": 100}), ("tiling", {"holes": -4})):
        with pytest.raises(ValueError):
            pack.build(kind, [(4, 4)], 1, 1, **kwargs)
    out = subprocess.run(
        [sys.executable, "-m", "puzzlesolvers", "pack", "numberlink", "--sizes", "14x14",
         "--count", "50", "--seed", "1", "-o", str(tmp_path / "no" / "x.json")],
        cwd=ROOT, capture_output=True, text=True, timeout=20)
    assert out.returncode == 2 and "cannot write" in out.stderr and "Traceback" not in out.stderr


@needs_sat
def test_rating_does_not_depend_on_how_the_pieces_are_drawn():
    puzzle = tiling.generate(random.Random(6), 6, 6, holes=8, rotate=True, reflect=True)
    want = difficulty.rate(puzzle)
    rng = random.Random(0)
    for _ in range(4):
        redrawn = []
        for piece in puzzle.pieces:
            cells = rng.choice(sorted(tiling.orientations(piece.cells, True, True), key=sorted))
            redrawn.append(tiling.Piece(piece.name, cells, piece.count))
        rng.shuffle(redrawn)
        again = Tiling(puzzle.board, redrawn, rotate=True, reflect=True)
        assert difficulty.rate(again) == want


def test_the_builder_never_repeats_a_puzzle_under_other_letters():
    made = pack.build("numberlink", [(4, 4)], 40, 1, pairs=3)
    shapes = [difficulty.orientation(pack.load_puzzle("numberlink", level["puzzle"]), 0).to_text()
              for level in made["levels"]]
    assert len(set(shapes)) == len(shapes) == 40
    assert pack.verify(made) == []


@pytest.mark.parametrize("kind,change", [
    ("numberlink", lambda spec: {**spec, "grid": spec["grid"].lower()}),
    ("numberlink", lambda spec: {**spec, "note": "x"}),
    ("tiling", lambda spec: {**spec, "pieces": spec["pieces"][::-1]}),
])
def test_a_repeated_level_is_noticed_however_it_is_written(kind, change):
    size = (4, 4) if kind == "numberlink" else (6, 4)
    made = pack.build(kind, [size], 2, 1)
    first, second = made["levels"]
    second = {**first, "level": second["level"], "puzzle": change(first["puzzle"])}
    forged = {**made, "levels": [first, second]}
    assert any("same puzzle" in m for m in pack.verify(forged))


def test_a_pack_claiming_endless_levels_is_reported_not_crashed():
    made = pack.build("tiling", [(6, 4)], 1, 1)
    made["count"] = 10**12
    assert any("MemoryError" in m for m in pack.verify(made))


@pytest.mark.parametrize("kind,size", [("numberlink", (6, 6)), ("tiling", (6, 4)),
                                       ("starbattle", (6, 6))])
def test_a_pack_built_without_python_sat_checks_out(kind, size, monkeypatch):
    monkeypatch.setattr(numberlink_sat, "_Solver", None)
    made = pack.build(kind, [size], 3, 5)
    assert made["engine"] == "builtin"
    assert pack.verify(json.loads(pack.dumps(made))) == []
    assert pack.dumps(pack.build(kind, [size], 3, 5)) == pack.dumps(made)
    assert any(len(level["proof"]["steps"]) > 1 for level in made["levels"])


def test_the_pack_command_without_python_sat_is_the_same_under_any_hash_seed(tmp_path):
    out = []
    for hash_seed in ("1", "2"):
        path = tmp_path / f"{hash_seed}.json"
        code = ("import sys; sys.modules['pysat'] = None\n"
                "from puzzlesolvers.cli import main\n"
                f"sys.exit(main(['pack', 'numberlink', '--sizes', '10x10', '--count', '2', "
                f"'--seed', '3', '-o', {str(path)!r}]))\n")
        done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True,
                              text=True, env={**os.environ, "PYTHONHASHSEED": hash_seed})
        assert done.returncode == 0, done.stderr
        assert "built-in solver" in done.stderr
        out.append(path.read_bytes())
    assert out[0] == out[1]
    assert pack.verify(json.loads(out[0])) == []


"""Star Battle: the exact cover model, the generator and the command line."""

import random
import shlex
from itertools import combinations

import pytest

from puzzlesolvers import StarBattle, certify, deduce, numberlink_sat, starbattle
from puzzlesolvers.cli import starbattle_main


def brute(grid, stars):
    """Every solution, by choosing each row's columns in turn. Shares no code
    with the library: this is the reference."""
    height, width = len(grid), len(grid[0])
    labels = {label for row in grid for label in row}
    if not width == height == len(labels):
        return []
    rows = [c for c in combinations(range(width), stars)
            if all(b - a > 1 for a, b in zip(c, c[1:]))]
    found, chosen = [], []
    in_column, in_region = [0] * width, dict.fromkeys(labels, 0)

    def put(y):
        if y == height:
            found.append([(x, r) for r, cols in enumerate(chosen) for x in cols])
            return
        for cols in rows:
            if chosen and any(abs(x - other) <= 1 for x in cols for other in chosen[-1]):
                continue
            for x in cols:
                in_column[x] += 1
                in_region[grid[y][x]] += 1
            if all(in_column[x] <= stars and in_region[grid[y][x]] <= stars for x in cols):
                chosen.append(cols)
                put(y + 1)
                chosen.pop()
            for x in cols:
                in_column[x] -= 1
                in_region[grid[y][x]] -= 1

    put(0)
    return found


def random_regions(rng, size, stars):
    """Connected regions grown from random squares: no regard to any answer."""
    seeds = rng.sample([(x, y) for x in range(size) for y in range(size)], size)
    owner = starbattle._grow(rng, size, seeds)
    return [[f"r{owner[x, y]}" for x in range(size)] for y in range(size)]


def puzzles(sizes, stars, each, seed):
    rng = random.Random(seed)
    for size in sizes:
        for _ in range(each):
            yield StarBattle(random_regions(rng, size, stars), stars)
            # and ones that are sure to have at least one answer
            made = starbattle.generate(rng, size, stars)
            grid = [row[:] for row in made.grid]
            for _ in range(3):                  # loosened: often several answers
                x, y = rng.randrange(size), rng.randrange(size)
                nx, ny = rng.choice(starbattle._neighbours((x, y), size))
                grid[y][x] = grid[ny][nx]
            yield StarBattle(grid, stars)


def agree(cases):
    seen = set()
    for puzzle in cases:
        expected = sorted(sorted(s) for s in brute(puzzle.grid, puzzle.stars))
        assert sorted(sorted(s) for s in puzzle.solutions()) == expected, puzzle.to_text()
        assert puzzle.count(2) == min(2, len(expected))
        for solution in expected[:3]:
            assert puzzle.check(solution) == []
        seen.add(min(2, len(expected)))
    assert seen == {0, 1, 2}                    # every kind of case came up


def test_search_agrees_with_brute_force_one_star():
    agree(puzzles((4, 5, 6, 7), 1, 250, seed=1))


def test_search_agrees_with_brute_force_two_stars():
    agree(puzzles((8, 9), 2, 40, seed=2))


@pytest.mark.parametrize("sizes, stars, each", [((4, 5, 6), 1, 40), ((8, 9), 2, 8)])
def test_clauses_deduction_and_search_agree(sizes, stars, each):
    for puzzle in puzzles(sizes, stars, each, seed=3):
        expected = sorted(puzzle.placement_vars(s) for s in puzzle.solutions(20))
        if len(expected) == 20:
            continue
        clauses, _ = puzzle.cnf()
        n = puzzle.width * puzzle.height
        found = []
        with numberlink_sat.solver(clauses, "builtin") as sat:
            while sat.solve():
                true = [v for v in sat.get_model() if 0 < v <= n]
                found.append(true)
                sat.add_clause([-v for v in true])
        assert sorted(found) == expected, puzzle.to_text()
        assert sorted(deduce.solve(puzzle.logic_model(), limit=20).solutions) == expected


def test_uneven_counts_have_no_answer_and_say_so_at_once():
    for text in ("A,A,A.B,B,B", "A,A,A,A.A,A,A,A.B,B,B,B.B,B,B,B"):
        puzzle = StarBattle.from_text(text)
        assert puzzle.solve() is None and puzzle.count() == 0
        assert puzzle.rate().solvable is False
        assert deduce.solve(puzzle.logic_model()).solutions == []
        assert [] in puzzle.cnf()[0]


def test_bad_puzzles_are_refused():
    for text, stars in (("4.4.4.4", 1), ("A,-1.B,B", 1), ("A,B.B,A", 0), ("", 1), ("A,A.B", 1)):
        with pytest.raises(ValueError):
            StarBattle.from_text(text, stars)
    with pytest.raises(ValueError):
        StarBattle([["A", "A"], ["B"]])


def test_check_judges_every_rule_by_itself():
    rows = [[f"r{y}"] * 6 for y in range(6)]            # region i is row i
    by_rows = StarBattle(rows)
    # right in every row and region, nothing touching, but one column twice
    problems = by_rows.check([(0, 0), (2, 1), (4, 2), (0, 3), (3, 4), (5, 5)])
    assert problems and all("column" in p for p in problems)
    # every way to place stars by rows and columns: only the regions are left
    puzzle = starbattle.generate(random.Random(2), 6)
    answer = sorted(puzzle.solve())
    placements = starbattle._matrix(6, 6, 1, []).solutions()
    wrong = 0
    for rows_chosen in placements:
        stars = sorted((r % 6, r // 6) for r in rows_chosen)
        problems = puzzle.check(stars)
        assert (problems == []) == (stars == answer)
        assert all("region" in p for p in problems)
        wrong += stars != answer
    assert wrong > 50
    # touching, in each of the four directions
    board = StarBattle([["r0"] * 4 for _ in range(4)])
    for other in ((2, 1), (1, 2), (2, 2), (0, 2)):
        assert any("touch" in p for p in board.check([(1, 1), other])), other
        assert any("touch" in p for p in board.check([other, (1, 1)])), other
    assert not any("touch" in p for p in board.check([(1, 1), (3, 1), (1, 3), (3, 3)]))


def test_labels_and_star_counts_must_survive_writing_down():
    for label in ("1", "-2", "a,b", "a.b", " a", "", "9" * 30):
        with pytest.raises(ValueError):
            StarBattle([[label]])
    with pytest.raises(ValueError):
        StarBattle([["A"]], True)
    with pytest.raises(ValueError, match="too many"):
        StarBattle.from_text("100000000000")


def test_check_says_what_is_wrong():
    puzzle = starbattle.generate(random.Random(0), 6)
    answer = puzzle.solve()
    assert puzzle.check(answer) == []
    assert puzzle.check(set(answer)) == [] and puzzle.check([list(c) for c in answer]) == []
    x, y = answer[0]
    assert any("row" in p and "0 stars" in p for p in puzzle.check(answer[1:]))
    assert any("twice" in p for p in puzzle.check(answer + [answer[0]]))
    assert any("off the grid" in p for p in puzzle.check(answer + [(99, 0)]))
    near = (x + 1 if x < 5 else x - 1, y)
    assert any("touch" in p for p in puzzle.check(answer + [near]))
    for bad in (None, 7, "stars", [1], [(0,)], [(0.5, 1)], [(True, 0)], [None], {"a": (0, 0)}):
        assert puzzle.check(bad), bad


@pytest.mark.parametrize("size, stars", [(1, 1), (4, 1), (7, 1), (10, 1), (8, 2), (10, 2),
                                         (12, 3)])
def test_generated_puzzles_are_unique_connected_and_repeatable(size, stars):
    puzzle = starbattle.generate(random.Random(11), size, stars)
    assert len(brute(puzzle.grid, stars)) == 1
    assert len(puzzle.regions) == size
    assert all(starbattle._connected(set(cells)) for cells in puzzle.regions.values())
    assert starbattle.generate(random.Random(11), size, stars).to_text() == puzzle.to_text()
    again = StarBattle.from_text(puzzle.to_text(), stars)
    assert again.to_text() == puzzle.to_text() and again.solve() == puzzle.solve()


def test_large_grids_use_regions_of_unlike_size_and_stay_unique():
    for seed in range(3):
        puzzle = starbattle.generate(random.Random(seed), 14)
        assert puzzle.count(2) == 1 and len(puzzle.regions) == 14
        assert all(starbattle._connected(set(cells)) for cells in puzzle.regions.values())
    rng = random.Random(1)
    seeds = [(0, 0), (4, 4), (0, 4), (4, 0)]
    owner = starbattle._grow(rng, 5, seeds, uneven=4)
    assert len(owner) == 25 and [owner[c] for c in seeds] == [0, 1, 2, 3]
    assert all(starbattle._connected({c for c, i in owner.items() if i == k}) for k in range(4))


def test_generator_refuses_what_cannot_exist():
    for size, stars in ((2, 1), (3, 1), (7, 2), (6, 2), (5, 0), (0, 1), (9, 3)):
        with pytest.raises(ValueError):
            starbattle.generate(random.Random(0), size, stars)


@pytest.mark.skipif(not numberlink_sat.available(), reason="python-sat not installed")
def test_uniqueness_proof():
    puzzle = starbattle.generate(random.Random(4), 9)
    answer = puzzle.solve()
    proof = certify.prove(puzzle, answer)
    assert certify.verify(puzzle, answer, proof) == []
    other = starbattle.generate(random.Random(5), 9)
    assert certify.verify(other, other.solve(), proof)          # not its proof
    loose = StarBattle.from_text("A,B,C,D.A,B,C,D.A,B,C,D.A,B,C,D")     # two answers
    assert loose.count() == 2
    with pytest.raises(ValueError):
        certify.prove(loose, loose.solve())


def test_command_line(capsys):
    for stars in ("1", "2"):
        size = "8x8" if stars == "2" else "6x6"
        assert starbattle_main(["--generate", size, "--stars", stars, "--seed", "3"]) == 0
        line = next(l for l in capsys.readouterr().out.splitlines() if l.startswith("Puzzle: "))
        assert starbattle_main(shlex.split(line[len("Puzzle: "):]) + ["--difficulty",
                                                                      "--backend", "builtin"]) == 0
        out = capsys.readouterr().out
        assert "Solution 1:" in out and "Difficulty: " in out
    assert starbattle_main(["-g", "A,A.B,B"]) == 1
    assert "No solution." in capsys.readouterr().out
    assert starbattle_main(["--generate", "3x3"]) == 1
    assert starbattle_main(["-g", "A,-1.B,B"]) == 1
    assert "error:" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        starbattle_main(["--generate", "6x5"])


@pytest.mark.parametrize("size", [4, 6, 8, 10])
def test_one_star_puzzles_give_no_star_away(size):
    for seed in range(20 if size < 9 else 6):
        puzzle = starbattle.generate(random.Random(seed), size)
        assert min(len(cells) for cells in puzzle.regions.values()) >= 2, (size, seed)
        assert puzzle.count(2) == 1

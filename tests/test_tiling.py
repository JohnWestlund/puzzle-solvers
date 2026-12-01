import random

import pytest

from puzzlesolvers.tiling import (PENTOMINOES, TETROMINOES, Piece, Tiling, generate,
                                  orientations)


def rect(w, h):
    return {(x, y) for x in range(w) for y in range(h)}


def test_orientation_counts():
    counts = {n: len(orientations(s, rotate=True, reflect=True)) for n, s in PENTOMINOES.items()}
    assert counts == {"F": 8, "I": 2, "L": 8, "N": 8, "P": 8, "T": 4, "U": 4,
                      "V": 4, "W": 4, "X": 1, "Y": 8, "Z": 4}
    assert len(orientations(TETROMINOES["S"])) == 1


def test_identical_pieces_count_once():
    t = Tiling.from_text("4.4", ["2.2", "2.2"])
    assert t.count(None) == 1


def test_dominoes_on_2x3_without_and_with_rotation():
    vertical = Piece("v", frozenset({(0, 0), (0, 1)}), count=3)
    assert Tiling(rect(3, 2), [vertical]).count(None) == 1
    assert Tiling(rect(3, 2), [vertical], rotate=True).count(None) == 3


def test_pentominoes_3x20_has_eight_tilings():
    pieces = [Piece(n, s) for n, s in PENTOMINOES.items()]
    assert Tiling(rect(20, 3), pieces, rotate=True, reflect=True).count(None) == 8


def test_pentominoes_6x10_solves_fast():
    pieces = [Piece(n, s) for n, s in PENTOMINOES.items()]
    t = Tiling(rect(10, 6), pieces, rotate=True, reflect=True)
    sol = t.solve()
    assert sol is not None and t.check(sol) == []


def test_area_mismatch_is_unsolvable():
    assert Tiling.from_text("3", ["2", "2"]).solve() is None


def test_use_at_most():
    t = Tiling(rect(4, 1), [Piece("d", frozenset({(0, 0), (1, 0)}), count=5)], use_all=False)
    assert t.count(None) == 1


def test_check_reports_problems():
    t = Tiling.from_text("2.2", ["2", "2"])
    assert t.check([("a", frozenset({(0, 0), (1, 0)}))])          # incomplete
    assert t.check([("a", frozenset({(0, 0), (0, 1)})),
                    ("a", frozenset({(1, 0), (1, 1)}))])          # needs rotation
    ok = [("a", frozenset({(0, 0), (1, 0)})), ("a", frozenset({(0, 1), (1, 1)}))]
    assert t.check(ok) == []


def test_board_with_a_hole_in_the_old_format():
    # A 3x3 ring (wall run in the middle row), two bars and two single cells.
    t = Tiling.from_text("3.1,-1,1.3", ["3", "3", "1", "1"])
    assert t.count(None) == 1


@pytest.mark.parametrize("seed", range(5))
def test_generator_is_deterministic_and_solvable(seed):
    a = generate(random.Random(seed), 6, 6, holes=4)
    b = generate(random.Random(seed), 6, 6, holes=4)
    assert a.to_text() == b.to_text()
    sol = a.solve()
    assert sol is not None and a.check(sol) == []


def test_generator_unique():
    t = generate(random.Random(1), 6, 5, holes=2, unique=True)
    assert t.count(limit=2) == 1

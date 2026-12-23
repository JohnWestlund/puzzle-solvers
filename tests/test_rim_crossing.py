"""Two pairs whose ends take turns around the edge can never both be joined."""

import itertools
import json

import pytest

from puzzlesolvers import Numberlink, SearchStats, numberlink_sat, webapi
from puzzlesolvers.cli import numberlink_main


def raw_solvable(p: Numberlink) -> bool:
    """The SAT model on its own, with neither shortcut."""
    engine = None if numberlink_sat.available() else "builtin"
    return next(numberlink_sat.solutions(p, 1, shortcut=False, engine=engine), None) is not None


def rim(width: int, height: int) -> list:
    return [(x, y) for y in range(height) for x in range(width)
            if x in (0, width - 1) or y in (0, height - 1)]


@pytest.mark.parametrize("size", [(2, 2), (2, 4), (3, 3), (4, 3), (4, 4)])
def test_two_pairs_on_the_edge_join_exactly_when_they_do_not_alternate(size):
    seen = set()
    for a, b, c, d in itertools.permutations(rim(*size), 4):
        if a > b or c > d or a > c:
            continue
        p = Numberlink(*size, {"A": (a, b), "B": (c, d)}, fill=False)
        crossing = p.rim_crossing() is not None
        assert raw_solvable(p) != crossing, p.to_text()
        seen.add(crossing)
    assert seen == {True, False}


@pytest.mark.parametrize("size", [(1, 4), (5, 1)])
def test_a_grid_one_square_wide(size):
    cells = [(x, y) for y in range(size[1]) for x in range(size[0])]
    for a, b, c, d in itertools.permutations(cells, 4):
        p = Numberlink(*size, {"A": (a, b), "B": (c, d)}, fill=False)
        if p.rim_crossing():
            assert not raw_solvable(p), p.to_text()


def test_walls_do_not_make_a_crossing_possible():
    pairs = {"A": ((0, 0), (3, 3)), "B": ((3, 0), (0, 3))}
    walls = [(x, y) for x in range(4) for y in range(4) if (x, y) not in sum(pairs.values(), ())]
    for hole in itertools.combinations(walls, 3):
        for fill in (True, False):
            p = Numberlink(4, 4, pairs, set(hole), fill)
            assert p.rim_crossing() == ("A", "B") and not raw_solvable(p)


def test_an_end_inside_the_grid_is_left_to_the_search():
    p = Numberlink(5, 5, {"A": ((0, 0), (4, 4)), "B": ((4, 0), (2, 2))}, fill=False)
    assert p.rim_crossing() is None and p.count(1) == 1


def corners(side: int, **options) -> Numberlink:
    m = side - 1
    return Numberlink(side, side, {"A": ((0, 0), (m, m)), "B": ((m, 0), (0, m))}, **options)


@pytest.mark.parametrize("fill", [True, False])
def test_neither_backend_searches_a_crossing_puzzle(monkeypatch, fill):
    """Both ran past half a minute on this before the check."""
    def never(*args, **kwargs):
        raise AssertionError("a SAT model was built")

    monkeypatch.setattr(numberlink_sat, "Model", never)
    p = corners(12, fill=fill)
    assert list(p.solutions(2, SearchStats(max_nodes=10), backend="search")) == []
    assert list(p.solutions(2, backend="builtin")) == []


def test_the_page_and_the_command_line_say_why(capsys):
    p = corners(10)
    reason = p.why_unsolvable()
    assert "A, B, A, B" in reason and "cross" in reason
    reply = json.loads(webapi.handle(json.dumps(
        {"op": "solve", "type": "numberlink", "grid": p.to_text()})))
    assert reply["status"] == "none" and reply["reason"] == reason
    assert numberlink_main(["-g", p.to_text()]) == 1
    assert f"No solution. {reason}" in capsys.readouterr().out

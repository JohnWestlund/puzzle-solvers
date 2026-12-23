import pytest

from puzzlesolvers import ExactCover, SearchBudgetExceeded, SearchStats, gridfmt
from puzzlesolvers.core import Rating


@pytest.mark.parametrize("text", ["A,3,B.5.A,3,B", "-1,2.3", "1,-2,1.0.4", "2,x,-1"])
def test_gridfmt_round_trip(text):
    rows = gridfmt.parse(text)
    assert gridfmt.parse(gridfmt.format(rows)) == rows


def test_gridfmt_decimal_and_escapes():
    rows = gridfmt.parse("\\-1,10;12")
    assert [len(r) for r in rows] == [12, 12]
    assert rows[0][0] is gridfmt.WALL and rows[0][1] is gridfmt.OPEN


def test_shape_text_keeps_blank_rows():
    cells = {(0, 0), (0, 2)}
    assert gridfmt.cells_of(gridfmt.parse(gridfmt.shape_text(cells)),
                            keep=lambda c: c is gridfmt.OPEN) == cells


def test_exact_cover_knuth_example():
    # Knuth's "Dancing Links" example: exactly one cover, rows B, D, F.
    rows = [[3, 5, 6], [1, 4, 7], [2, 3, 6], [1, 4], [2, 7], [4, 5, 7]]
    ec = ExactCover(rows, primary={c: 1 for c in range(1, 8)})
    assert list(ec.solutions()) == [[0, 3, 4]]


def test_exact_cover_capacity_counts_each_solution_once():
    # Cover 4 cells in a line with 2 identical dominoes: one way, not two.
    rows = [[0, 1, "d"], [1, 2, "d"], [2, 3, "d"]]
    ec = ExactCover(rows, primary={0: 1, 1: 1, 2: 1, 3: 1, "d": 2})
    assert list(ec.solutions()) == [[0, 2]]


def test_exact_cover_secondary_is_optional():
    rows = [[0, "x"], [1, "x"], [0], [1]]
    ec = ExactCover(rows, primary={0: 1, 1: 1}, secondary={"x": 1})
    assert sorted(ec.solutions()) == [[0, 3], [1, 2], [2, 3]]


def test_node_budget_raises():
    rows = [[i] for i in range(10)] + [[i, i + 1] for i in range(9)]
    ec = ExactCover(rows, primary={i: 1 for i in range(10)})
    with pytest.raises(SearchBudgetExceeded):
        list(ec.solutions(stats=SearchStats(max_nodes=5)))


def test_rating_score_rises_with_guessing():
    easy = Rating(True, True, nodes=10, guesses=0, max_guess_depth=0, size=9)
    hard = Rating(True, True, nodes=10, guesses=4, max_guess_depth=3, size=9)
    assert hard.score > easy.score


def test_grid_text_cannot_ask_for_all_memory():
    for text in ("100000000000", "-100000000000", "600000,600000", ".".join(["600000", "600000"]),
                 "2000." + ".".join(["1"] * 1000)):
        with pytest.raises(ValueError, match="too many"):
            gridfmt.parse(text)
    assert len(gridfmt.parse("1000000")[0]) == 1_000_000

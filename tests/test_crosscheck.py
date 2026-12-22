"""The two backends agree on random puzzles up to 8x8 (tools/crosscheck.py),
and the parity shortcut they share never rejects a solvable puzzle."""

import random
import sys
from pathlib import Path

import pytest

from puzzlesolvers import Numberlink, numberlink_sat
from test_numberlink import brute_colorings

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import crosscheck  # noqa: E402


@pytest.mark.skipif(not numberlink_sat.available(), reason="python-sat not installed")
def test_backends_agree_on_2000_random_puzzles(capsys):
    status = crosscheck.main(["--count", "2000", "--seed", "1", "--progress", "0"])
    out = capsys.readouterr().out
    assert status == 0, out
    assert "2000 puzzles, 0 mismatches" in out


def test_parity_never_rejects_a_solvable_puzzle():
    rng = random.Random(31)
    rejected = 0
    for _ in range(600):
        w, h = rng.randint(1, 5), rng.randint(1, 4)
        cells = [(x, y) for x in range(w) for y in range(h)]
        rng.shuffle(cells)
        k = rng.randint(1, min(3, max(1, len(cells) // 2)))
        if 2 * k > len(cells):
            continue
        pairs = {"ABC"[i]: (cells[2 * i], cells[2 * i + 1]) for i in range(k)}
        walls = set(cells[2 * k:2 * k + rng.randint(0, 4)])
        p = Numberlink(w, h, pairs, walls)
        if not p.parity_ok():
            rejected += 1
            assert not brute_colorings(p), p.to_text()
    assert rejected > 50


@pytest.mark.parametrize("backend", ["search", "sat"])
def test_parity_shortcut_answers_large_hopeless_puzzles_at_once(backend):
    if backend == "sat" and not numberlink_sat.available():
        pytest.skip("python-sat not installed")
    # Either search alone takes minutes or worse on this one.
    p = Numberlink.from_text("14.6,B,B,6.14.3,A,3,A,6" + ".14" * 10)
    assert not p.parity_ok()
    assert p.count(2, backend=backend) == 0

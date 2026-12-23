"""The two Numberlink backends, and choosing between them."""

import random
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from puzzlesolvers import Numberlink, SearchBudgetExceeded, SearchStats, numberlink_sat
from puzzlesolvers.cli import numberlink_main
from test_numberlink import brute_colorings, colorings

ROOT = Path(__file__).resolve().parent.parent
BACKENDS = ["search"] + (["sat"] if numberlink_sat.available() else [])
needs_sat = pytest.mark.skipif(not numberlink_sat.available(), reason="python-sat not installed")


def paths(puzzle, backend, limit=None):
    """The solutions as a sorted list, comparable between backends."""
    return sorted(sorted(s.items()) for s in puzzle.solutions(limit, backend=backend))


@pytest.mark.parametrize("backend", BACKENDS)
def test_against_brute_force(backend):
    rng = random.Random(11)
    for _ in range(300):
        w, h = rng.randint(2, 5), rng.randint(2, 4)
        cells = [(x, y) for x in range(w) for y in range(h)]
        rng.shuffle(cells)
        k = rng.randint(1, 3)
        if 2 * k > len(cells):
            continue
        pairs = {"ABC"[i]: (cells[2 * i], cells[2 * i + 1]) for i in range(k)}
        walls = set(cells[2 * k:2 * k + rng.randint(0, 3)])
        p = Numberlink(w, h, pairs, walls)
        sols = list(p.solutions(backend=backend))
        assert all(p.check(s) == [] for s in sols), p.to_text()
        assert colorings(p, sols) == brute_colorings(p), p.to_text()


@needs_sat
@pytest.mark.parametrize("fill", [True, False])
def test_backends_list_the_same_paths(fill):
    rng = random.Random(23)
    for _ in range(300):
        w, h = rng.randint(1, 5), rng.randint(1, 4)
        cells = [(x, y) for x in range(w) for y in range(h)]
        rng.shuffle(cells)
        k = rng.randint(0, min(3, len(cells) // 2))
        pairs = {"ABC"[i]: (cells[2 * i], cells[2 * i + 1]) for i in range(k)}
        walls = set(cells[2 * k:2 * k + rng.randint(0, 3)])
        p = Numberlink(w, h, pairs, walls, fill=fill)
        assert paths(p, "sat") == paths(p, "search"), (p.to_text(), fill)


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("text,count", [
    ("A,A", 1),
    ("A,A,-1,1", 0),                  # an open cell with no neighbours
    ("A,A.-2.2", 0),                  # open cells that could only form a loop
    ("A,A.2.2", 1),                   # the path takes in the whole block
    ("A,B.B,A", 0),
    ("1,1,B,1.1,1,1,1.1,1,1,B.A,1,1,A", 4),
])
def test_known_counts(backend, text, count):
    assert Numberlink.from_text(text).count(None, backend=backend) == count


@pytest.mark.parametrize("backend", BACKENDS)
def test_limit_and_stats(backend):
    p = Numberlink.from_text("1,1,B,1.1,1,1,1.1,1,1,B.A,1,1,A")
    stats = SearchStats()
    assert len(list(p.solutions(2, stats, backend=backend))) == 2
    assert stats.solutions == 2
    assert list(p.solutions(0, backend=backend)) == []


@pytest.mark.parametrize("backend", BACKENDS)
def test_budget(backend):
    p = Numberlink.from_text("A,7.8.8.B,7.8.8.7,A.7,B")
    with pytest.raises(SearchBudgetExceeded):
        list(p.solutions(stats=SearchStats(max_nodes=2), backend=backend))


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("limit", [0, -1])
def test_limit_below_one_gives_nothing(backend, limit):
    assert Numberlink.from_text("A,3,A").count(limit, backend=backend) == 0


@needs_sat
def test_sat_budget_is_cumulative_and_not_overshot():
    p = Numberlink.from_text("A,4,A")
    stats = SearchStats(max_nodes=0, guesses=1)     # already over budget
    with pytest.raises(SearchBudgetExceeded):
        list(p.solutions(stats=stats, backend="sat"))


@needs_sat
@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")
def test_ctrl_c_during_sat_is_a_keyboard_interrupt():
    # Two paths that would have to cross: hopeless, and slow for SAT to prove
    # once the check that sees it at once is off. The signal has to come from outside: the solver holds Python's lock.
    code = ("from puzzlesolvers import Numberlink\n"
            "Numberlink.rim_crossing = lambda self: None\n"
            "p = Numberlink(16, 16, {'A': ((0, 0), (15, 15)), 'B': ((15, 0), (0, 15))})\n"
            "print('solving', flush=True)\n"
            "try:\n"
            "    p.count(2, backend='sat')\n"
            "    print('finished first')\n"
            "except KeyboardInterrupt:\n"
            "    print('interrupted')\n")
    with subprocess.Popen([sys.executable, "-c", code], cwd=ROOT, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
        try:
            assert child.stdout.readline() == "solving\n"
            time.sleep(2)
            child.send_signal(signal.SIGINT)
            out, err = child.communicate(timeout=60)
        finally:
            child.kill()
    assert out == "interrupted\n", out + err


def test_unknown_backend():
    with pytest.raises(ValueError):
        Numberlink.from_text("A,A").solutions(backend="magic")


@needs_sat
def test_default_backend_choice(monkeypatch):
    calls = []
    real = numberlink_sat.solutions
    monkeypatch.setattr(numberlink_sat, "solutions",
                        lambda *a, **k: calls.append(1) or real(*a, **k))
    p = Numberlink.from_text("A,A")
    p.solve()
    assert calls == [1]
    p.rate()                                    # ratings come from the search
    list(p.solutions(stats=SearchStats()))      # so do search statistics
    assert calls == [1]


def test_search_is_the_default_without_python_sat():
    code = ("import sys; sys.modules['pysat'] = None\n"
            "from puzzlesolvers import Numberlink, numberlink_sat\n"
            "assert not numberlink_sat.available()\n"
            "assert Numberlink.from_text('A,2,B.4.A,2,B').count() >= 1\n"
            "try:\n"
            "    Numberlink.from_text('A,A').solve(backend='sat')\n"
            "except ImportError as e:\n"
            "    print(e)\n")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert "needs python-sat" in out.stdout


@pytest.mark.parametrize("backend", BACKENDS)
def test_cli_backend_option(backend, capsys):
    assert numberlink_main(["-g", "A,2,B.4.A,2,B", "--backend", backend]) == 0
    assert "Solution 1" in capsys.readouterr().out

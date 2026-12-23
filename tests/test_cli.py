import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(*args):
    return subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True)


def test_old_connections_command():
    out = run("connections.py", "-g", "1,1,B,1.1,1,1,1.1,1,1,B.A,1,1,A", "-m", "-1")
    assert out.returncode == 0 and out.stdout.count("Solution") == 4


def test_old_tangram_command():
    out = run("tangram.py", "-s", "-b", "4.4", "-p", "2.2", "2.2", "-v")
    assert out.returncode == 0 and "Solution 1" in out.stdout


def test_generate_commands():
    assert run("-m", "puzzlesolvers", "numberlink", "--generate", "6x6", "--seed", "1").returncode == 0
    assert run("-m", "puzzlesolvers", "tiling", "--generate", "6x4", "--seed", "1").returncode == 0


def test_a_generated_tiling_line_can_be_pasted_back():
    # seed 1 has pieces that start with a wall, which needs a backslash
    out = run("-m", "puzzlesolvers", "tiling", "--generate", "6x6", "--holes", "4", "--seed", "1")
    line = next(l for l in out.stdout.splitlines() if l.startswith("Puzzle: "))
    assert "'\\-1," in line
    again = run("-m", "puzzlesolvers", "tiling", *shlex.split(line[len("Puzzle: "):]))
    assert again.returncode == 0, again.stderr

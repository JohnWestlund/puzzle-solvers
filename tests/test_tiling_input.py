"""Bad tiling input gets a message, not a traceback: the command line (which
``tangram.py`` runs) and the request handler the web page calls."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from puzzlesolvers import cli, webapi
from puzzlesolvers.cli import tiling_main

ROOT = Path(__file__).resolve().parents[1]

# board, pieces, what the command line says
BAD_TEXT = [
    ("2", [""], "Piece 1 is empty."),
    ("2", ["2", ""], "Piece 2 is empty."),
    ("2", ["0"], "Piece 1 has no squares."),
    ("2", ["-2"], "Piece 1 has no squares."),
    ("2", ["..."], "Piece 1 has no squares."),
    ("3", ["x", "2"], "Piece 1: 'x' is not a number."),
    ("2", ["2", "x"], "Piece 2: 'x' is not a number."),
    ("2", ["1,x"], "Piece 1: 'x' is not a number."),
    ("2", ["1e3"], "Piece 1: '1e3' is not a number."),
    ("", ["1"], "The board is empty."),
    ("0", ["1"], "The board has no squares to cover."),
    ("...", ["1"], "The board has no squares to cover."),
    ("x", ["1"], "The board: 'x' is not a number."),
    ("2,x", ["2"], "The board: 'x' is not a number."),
    ("#2", ["1"], "The board: '#2' is not a number."),
    ("²", ["1"], "The board: '²' is not a number."),
    ("2\\2", ["4"], "The board: a backslash only goes before a '-'."),
    ("abcdefgh", ["1"], "The board: 'abcdefgh' is not a number."),
]


def refused(args, capsys) -> str:
    """The message the command line stops with (exit code 2, no traceback)."""
    with pytest.raises(SystemExit) as stop:
        tiling_main(args)
    assert stop.value.code == 2
    return capsys.readouterr().err


@pytest.mark.parametrize("board, pieces, message", BAD_TEXT)
def test_bad_text_on_the_command_line(board, pieces, message, capsys):
    assert message in refused(["-b", board, "-p", *pieces], capsys)


@pytest.mark.parametrize("args, message", [
    (["-b", "999999999", "-p", "1"], "The board is too large."),
    (["-b", "1" * 5000, "-p", "1"], "The board is too large."),
    (["-b", "abcdefghijkl", "-p", "1"], "The board: 'abcdefgh...' is not a number."),
    (["-b", "2", "-p", "999999999"], "Piece 1 is too large."),
    (["-b", "20000", "-p", "1"], "too large to solve"),
    (["-b", "2"], "give at least one piece with -p"),
    (["-b", "2", "-p"], "give at least one piece with -p"),
    (["-b", "-1,2", "-p", "1"], "needs a backslash"),
    (["-b", "2", "-p", "-1,2"], "needs a backslash"),
    (["-b", "4", "-p", "4", "-m", "0"], "-m must be at least 1"),
    (["--generate", "0x0"], "width and height of 1 or more"),
    (["--generate=-1x3"], "width and height of 1 or more"),
    (["--generate", "1000000x1000000"], "up to 2500 squares"),
    (["--generate", "4x4", "--holes", "99"], "--holes must be from 0 to 15"),
    (["--generate", "4x4", "--holes", "-1"], "--holes must be from 0 to 15"),
    (["--generate", "3x3"], "9 squares to cover do not divide into pieces of 4"),
    (["--generate", "7x6"], "do not divide"),        # these two used to run for ever
    (["--generate", "8x8", "--pentominoes"], "do not divide"),
    (["--generate", "2x2", "--pentominoes"], "no puzzle found"),
])
def test_bad_options_on_the_command_line(args, message, capsys):
    assert message in refused(args, capsys)


def test_a_puzzle_too_deep_to_search(capsys):
    # one level of the search for each piece placed
    assert "too large to solve" in refused(["-b", ".".join(["40"] * 40), "-p", *["1"] * 1600],
                                           capsys)


def test_tangram_py_prints_no_traceback():
    ran = subprocess.run([sys.executable, "tangram.py", "-b", "2", "-p", "", "-s"],
                         cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert ran.returncode == 2
    assert "Piece 1 is empty." in ran.stderr and "Traceback" not in ran.stderr


@pytest.mark.parametrize("board, pieces, message", BAD_TEXT)
def test_bad_text_from_the_page(board, pieces, message):
    reply = json.loads(webapi.handle(json.dumps(
        {"op": "solve", "type": "tiling", "board": board, "pieces": pieces})))
    assert reply == {"ok": False, "error": message}


def test_a_piece_far_bigger_than_the_board_is_answered_at_once(capsys):
    assert tiling_main(["-b", "10000", "-p", "999999", "--rotate"]) == 1
    assert "No solution." in capsys.readouterr().out


def test_every_p_counts(capsys):
    assert tiling_main(["-b", "4", "-p", "2", "-p", "2"]) == 0


def test_the_backslash_hint_is_only_for_a_value_it_would_help(capsys):
    said = refused(["-b", "4", "-p", "4", "-m", "-1", "--bogus"], capsys)
    assert "--bogus" in said and "backslash" not in said


def test_a_generator_that_gives_up(capsys, monkeypatch):
    def give_up(*args, **kw):
        raise RuntimeError("no puzzle found")
    monkeypatch.setattr(cli, "generate_tiling", give_up)
    assert "no puzzle found; try another size" in refused(["--generate", "4x4"], capsys)

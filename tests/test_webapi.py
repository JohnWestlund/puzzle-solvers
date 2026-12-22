"""The web page's Python side, tested without a browser."""

import json

import pytest

from puzzlesolvers import numberlink_sat, webapi

needs_sat = pytest.mark.skipif(not numberlink_sat.available(), reason="python-sat not installed")


def ask(op="solve", **fields):
    return json.loads(webapi.handle(json.dumps({"op": op, **fields})))


@pytest.mark.parametrize("grid,status", [
    ("A,A", "unique"), ("A,2,B.4.A,2,B", "multiple"), ("A,B.B,A", "none"),
])
def test_numberlink_status(grid, status):
    reply = ask(type="numberlink", grid=grid)
    assert reply["ok"] and reply["status"] == status
    assert bool(reply["solution"]) == bool(reply["text"]) == (status != "none")


def test_reasons_for_no_solution():
    assert "chessboard" in ask(type="numberlink", grid="A,3,B.5.A,3,B")["reason"]
    tiling = dict(type="tiling", board="4.4")
    assert ask(**tiling, pieces=["2.2"])["reason"] == "The pieces cover 4 squares and the board has 8."
    assert "does not fit" in ask(**tiling, pieces=["4", "1.1.1.1"])["reason"]


def test_tiling_status_and_options():
    assert ask(type="tiling", board="4.4", pieces=["2.2", "2.2"])["status"] == "unique"
    assert ask(type="tiling", board="2.2.2", pieces=["1.1", "1.1", "1.1"])["status"] == "none"
    assert ask(type="tiling", board="2.2.2", pieces=["1.1", "1.1", "1.1"],
               rotate=True)["status"] == "multiple"
    assert ask(type="tiling", board="4", pieces=["2"] * 5, useAll=False)["status"] == "unique"


@pytest.mark.parametrize("request_", [
    dict(type="numberlink", grid=""), dict(type="numberlink"),
    dict(type="numberlink", grid="4.4"), dict(type="numberlink", grid="A,3"),
    dict(type="numberlink", grid="A,A,A"), dict(type="numberlink", grid="999999999,A,A"),
    dict(type="numberlink", grid="1" * 5000 + ",A,A"), dict(type="numberlink", grid=".".join("A" * 99)),
    dict(type="numberlink", grid="abcdefghijk,abcdefghijk"), dict(type="numberlink", grid=7),
    dict(type="tiling", board="4.4", pieces=[]), dict(type="tiling", board="4.4", pieces=["-2"]),
    dict(type="tiling", board="-4", pieces=["2"]), dict(type="tiling", board="4.4", pieces="2"),
    dict(type="tiling", board="4.4", pieces=["31"]), dict(type="sudoku"),
])
def test_bad_input_gets_a_message(request_):
    reply = ask(**request_)
    assert reply["ok"] is False and reply["error"], reply


def test_garbage_never_raises():
    for text in ("", "[", "[1]", "null", '{"op":"x"}', '{"op":"solve","type":["a"]}'):
        assert json.loads(webapi.handle(text))["ok"] is False


@needs_sat
def test_rating():
    reply = ask("rate", type="numberlink", grid="A,A")
    assert reply["ok"] and reply["words"] == "very easy" and reply["rating"]["score"] == 0.0
    assert ask("rate", type="tiling", board="4.4", pieces=["2.2", "2.2"])["ok"]


def test_too_deep_is_reported(monkeypatch):
    def deep(*a):
        raise RecursionError
    monkeypatch.setattr(webapi, "_solve", deep)
    assert "too large" in ask(type="numberlink", grid="A,A")["error"]

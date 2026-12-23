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
    for fill in (True, False):
        reply = ask(type="numberlink", grid="A,-1,A", fill=fill)
        assert reply["status"] == "none"
        assert reply["reason"] == "Walls cut the two A squares off from each other."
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


FOUR = "A,A,A,A.B,B,B,A.C,C,D,D.C,C,D,D"


def test_starbattle_status_and_solution():
    reply = ask(type="starbattle", grid=FOUR, stars=1)
    assert reply["status"] == "unique"
    assert reply["solution"] == [[2, 0], [0, 1], [3, 2], [1, 3]]
    assert reply["text"].count("*") == 4
    rows = "A,A,A,A.B,B,B,B.C,C,C,C.D,D,D,D"
    assert ask(type="starbattle", grid=rows, stars=1)["status"] == "multiple"


def test_starbattle_reasons_and_bad_input():
    assert ask(type="starbattle", grid="A,A.A,A")["reason"] == (
        "A 2 × 2 board needs exactly 2 regions; this one has 1.")
    assert "fewer squares than the 2 stars" in ask(
        type="starbattle", grid="A,B.B,B", stars=2)["reason"]
    for fields, words in [
        (dict(grid="A,B,C.A,B,C"), "square"), (dict(grid="A,1.B,B"), "region"),
        (dict(grid="A,-1.B,B"), "region"), (dict(grid="A,B.B,B", stars=4), "stars"),
        (dict(grid="A,B.B,B", stars=True), "stars"), (dict(grid="A,B.B,B", stars="1"), "stars"),
        (dict(grid=""), "empty"), (dict(grid="31,A.A,A"), "wider"),
    ]:
        reply = ask(type="starbattle", **fields)
        assert not reply["ok"] and words in reply["error"], (fields, reply)


def test_the_page_can_have_a_puzzle_made():
    reply = ask("generate", type="starbattle", size=6, stars=1, seed=3)
    assert reply == ask("generate", type="starbattle", size=6, stars=1, seed=3)
    assert ask(type="starbattle", grid=reply["grid"], stars=1)["status"] == "unique"
    two = ask("generate", type="starbattle", size=8, stars=2, seed=1)
    assert ask(type="starbattle", grid=two["grid"], stars=2)["status"] == "unique"


@pytest.mark.parametrize("fields", [
    dict(size=13, stars=1), dict(size=3, stars=1), dict(size=7, stars=2), dict(size=11, stars=2),
    dict(size=12, stars=3), dict(size="8", stars=1), dict(size=8, stars=True),
    dict(size=8, stars=1, seed="x"), dict(size=8, stars=1, type="numberlink"),
])
def test_the_page_refuses_to_make_what_would_take_too_long(fields):
    reply = ask("generate", **{"type": "starbattle", "seed": 1, **fields})
    assert not reply["ok"] and reply["error"].endswith(".")

"""The page's JavaScript copy of the grid text format matches the Python one."""

import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from puzzlesolvers import Numberlink, StarBattle, Tiling, gridfmt, tiling

GRID_JS = Path(__file__).resolve().parent.parent / "web" / "grid.js"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")


def javascript(calls: list) -> list:
    """Run ``[function, argument]`` pairs through web/grid.js."""
    return javascript_with([[name, [argument]] for name, argument in calls])


def javascript_with(calls: list) -> list:
    """The same for ``[function, arguments]`` pairs."""
    script = f"""
      import * as grid from {json.dumps(GRID_JS.as_uri())};
      let input = "";
      for await (const chunk of process.stdin) input += chunk;
      const out = JSON.parse(input).map(([name, argument]) => {{
        try {{ return {{ value: grid[name](...argument) }}; }}
        catch (error) {{ return {{ error: error.message }}; }}
      }});
      process.stdout.write(JSON.stringify(out));
    """
    done = subprocess.run([NODE, "--input-type=module", "-e", script], input=json.dumps(calls),
                          capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


def random_text(rng):
    """Grid text as a person might type it, run-length counts and all."""
    def token():
        kind = rng.random()
        if kind < 0.5:
            return str(rng.randint(-4, 4))
        if kind < 0.6:
            return ""
        return rng.choice(["A", "b", "ab", "#", "é", "x1", "1x", " B ", "+2"])
    rows = [",".join(token() for _ in range(rng.randint(1, 5))) for _ in range(rng.randint(1, 5))]
    text = rows[0]
    for row in rows[1:]:
        text += rng.choice([".", ";", ".."]) + row
    return ("\\" if rng.random() < 0.1 else "") + text


def test_parse_and_format_match_python():
    rng = random.Random(11)
    texts = [random_text(rng) for _ in range(1500)] + ["", ".", " ; ", "0", "A", "2.3.1"]
    parsed = javascript([["parseGrid", text] for text in texts])
    good = []
    for text, result in zip(texts, parsed):
        try:
            rows = gridfmt.parse(text)
        except ValueError:
            assert "error" in result, (text, result)
            continue
        assert result.get("value") == rows, (text, result, rows)
        good.append(rows)
    assert len(good) > 1000
    formatted = javascript([["formatGrid", rows] for rows in good])
    assert [r["value"] for r in formatted] == [gridfmt.format(rows) for rows in good]


def test_shape_text_matches_python():
    rng = random.Random(12)
    shapes = [sorted({(rng.randint(0, 5), rng.randint(0, 5)) for _ in range(rng.randint(1, 8))})
              for _ in range(300)]
    out = javascript([["shapeText", shape] for shape in shapes])
    assert [r["value"] for r in out] == [gridfmt.shape_text(shape) for shape in shapes]


def test_paste_reads_what_the_command_line_takes():
    cases = {
        "A,2,B.4.A,2,B": {"type": "numberlink", "grid": "A,2,B.4.A,2,B", "fill": True},
        "Puzzle: A,2,B.A,2,B": {"type": "numberlink", "grid": "A,2,B.A,2,B", "fill": True},
        "python -m puzzlesolvers numberlink -g '\\-1,A.A,1' --no-fill -m -1":
            {"type": "numberlink", "grid": "\\-1,A.A,1", "fill": False},
        "Puzzle: -b '2.2' -p '2' '1.1' --rotate":
            {"type": "tiling", "board": "2.2", "pieces": ["2", "1.1"], "rotate": True,
             "reflect": False},
        "python -m puzzlesolvers starbattle -g 'A,B.B,B' --stars 2 -m 2 --difficulty":
            {"type": "starbattle", "grid": "A,B.B,B", "stars": 2},
        "starbattle -g A,B.B,B --stars=2": {"type": "starbattle", "grid": "A,B.B,B", "stars": 2},
        "starbattle -g A,B.B,B": {"type": "starbattle", "grid": "A,B.B,B", "stars": 1},
        "-g 'A,B.B,B' --stars 1": {"type": "starbattle", "grid": "A,B.B,B", "stars": 1},
        'tiling -b "2.2" -p "2.2" --reflect -c':
            {"type": "tiling", "board": "2.2", "pieces": ["2.2"], "rotate": False,
             "reflect": True},
    }
    out = javascript([["parsePaste", text] for text in cases])
    assert [r.get("value", r) for r in out] == list(cases.values())


def test_paste_explains_what_is_wrong():
    cases = ["", "   ", "-b '2.2'", "-g", "--frobnicate", "-p '2'", "x" * 30000,
             "-g A,A --stars 4", "-g A,A --stars", "--stars 1", "starbattle --stars 1"]
    for result in javascript([["parsePaste", text] for text in cases]):
        assert result.get("error", "").endswith("."), result
    for result in javascript([["parseGrid", t] for t in
                              ["999999999", "31", ".".join(["1"] * 31), "abcdefghij", "A B",
                               "\uff13,A,1,A"]]):
        assert "error" in result, result


def test_every_example_is_what_its_name_says():
    script = f"""
      import {{ EXAMPLES, PRESETS }} from {json.dumps((GRID_JS.parent / "examples.js").as_uri())};
      import {{ parsePaste }} from {json.dumps(GRID_JS.as_uri())};
      const tiling = EXAMPLES.tiling.map(([name, text]) => [name, parsePaste(text)]);
      const stars = EXAMPLES.starbattle.map(([name, text]) => [name, parsePaste(text)]);
      process.stdout.write(JSON.stringify([EXAMPLES.numberlink, tiling, PRESETS, stars]));
    """
    done = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True,
                          text=True, check=True)
    numberlink, tilings, presets, stars = json.loads(done.stdout)
    expected = {"More than one answer": 2, "No answer": 0, "Twelve pentominoes, 10 × 6": 2}
    for name, grid in numberlink:
        found = Numberlink.from_text(grid).count(2, backend="builtin")
        assert found == expected.get(name, 1), name
    for name, puzzle in tilings:
        built = Tiling.from_text(puzzle["board"], puzzle["pieces"], rotate=puzzle["rotate"],
                                 reflect=puzzle["reflect"])
        assert built.count(2) == expected.get(name, 1), name
    for name, puzzle in stars:
        assert puzzle["type"] == "starbattle", name
        built = StarBattle.from_text(puzzle["grid"], puzzle["stars"])
        assert built.count(2) == expected.get(name, 1), name
        if "×" in name:
            assert name.startswith(f"{built.width} × {built.width}"), name
    names = {f"{letter} tetromino": shape for letter, shape in tiling.TETROMINOES.items()}
    names |= {f"{letter} pentomino": shape for letter, shape in tiling.PENTOMINOES.items()}
    for name, shape in names.items():
        got = tiling.normalize(gridfmt.cells_of(gridfmt.parse(presets[name])))
        assert tiling.canonical(got, True, True) == tiling.canonical(shape, True, True), name


def test_the_page_refuses_tiling_text_as_python_does():
    cases = [("", "Piece 1"), ("...", "Piece 1"), ("x", "Piece 1"), ("1,x", "Piece 2"),
             ("1e3", "Piece 1"), ("#2", "The board"), ("2,x", "The board"),
             ("...", "The board"), ("2\\2", "The board")]
    replies = javascript_with([["tilingRows", list(case)] for case in cases])
    for (text, what), reply in zip(cases, replies):
        with pytest.raises(ValueError) as python:
            tiling.squares(text, what)
        assert reply == {"error": str(python.value)}, text
    good = javascript_with([["tilingRows", ["\\-1,2.3", "The board"]]])
    assert good == [{"value": gridfmt.parse("\\-1,2.3")}]

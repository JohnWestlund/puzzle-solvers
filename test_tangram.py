import random
import re
import shlex
import string
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).parent


def run(*args):
    done = subprocess.run([sys.executable, str(HERE / "tangram.py"), *args],
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


def text(rows):
    """Rows of 0/1 in the board and piece notation."""
    return ";".join(",".join("1" if v else "0" for v in row) for row in rows)


def normal(cells):
    top = min(r for r, c in cells)
    left = min(c for r, c in cells)
    return frozenset((r - top, c - left) for r, c in cells)


def positions(free, piece):
    """Every way to put a piece, not turned, on free cells."""
    out = set()
    for r, c in free:
        ar, ac = min(piece)
        put = frozenset((r + pr - ar, c + pc - ac) for pr, pc in piece)
        if put <= free:
            out.add(put)
    return out


def coverable(free, pieces):
    if not free:
        return not pieces
    cell = min(free)
    return any(coverable(free - put, pieces[:i] + pieces[i + 1:])
               for i, piece in enumerate(pieces)
               for put in positions(free, piece) if cell in put)


def solution(out):
    """The cells under each letter in the printed answer."""
    lines = out[out.rindex("Solution found:"):].splitlines()[2:]
    cells = {}
    for r, line in enumerate(lines):
        if line.startswith("+"):
            break
        for c in range((len(line) - 2) // 2):
            letter = line[2 + 2 * c]
            if letter != " ":
                cells.setdefault(letter, set()).add((r, c))
    return cells


class Solve(unittest.TestCase):
    def check(self, board, pieces):
        """board: rows of 0/1; pieces: sets of (row, column)."""
        free = frozenset((r, c) for r, row in enumerate(board) for c, v in enumerate(row) if v)
        args = []
        for piece in pieces:
            height = max(r for r, c in piece) + 1
            width = max(c for r, c in piece) + 1
            args.append(text([[(r, c) in piece for c in range(width)] for r in range(height)]))
        out = run("-b", text(board), "-p", *args, "-s")
        for number, piece in enumerate(pieces, 1):
            fits = re.search(rf"Piece {number} fits (\d+) times", out)
            self.assertEqual(int(fits.group(1)), len(positions(free, normal(piece))), out)
        self.assertEqual("Solution found" in out, coverable(free, [normal(p) for p in pieces]), out)
        if "Solution found" in out:
            placed = solution(out)
            self.assertEqual(frozenset().union(*placed.values()), free, out)
            self.assertEqual(sum(map(len, placed.values())), len(free), out)
            for number, piece in enumerate(pieces, 1):
                self.assertEqual(normal(placed[string.ascii_letters[number - 1]]), normal(piece), out)
        return "Solution found" in out

    def test_piece_along_the_bottom_and_right(self):
        self.assertTrue(self.check([[1, 1], [1, 1], [1, 1]], [{(0, 0), (0, 1)}] * 3))
        self.assertTrue(self.check([[0, 0, 1], [1, 1, 1]], [{(0, 0)}, {(0, 0), (0, 1), (0, 2)}]))

    def test_random_boards_against_an_exact_cover(self):
        rng = random.Random(1)
        found = 0
        for _ in range(120):
            height, width = rng.randint(1, 4), rng.randint(1, 4)
            board = [[rng.random() < 0.8 for _ in range(width)] for _ in range(height)]
            free = [(r, c) for r in range(height) for c in range(width) if board[r][c]]
            if not free:
                continue
            # Cut the board into connected pieces, so that most have an answer.
            left, pieces = set(free), []
            while left:
                piece = {left.pop()}
                for _ in range(rng.randint(0, 3)):
                    near = [(r + dr, c + dc) for r, c in piece
                            for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)) if (r + dr, c + dc) in left]
                    if not near:
                        break
                    cell = rng.choice(sorted(near))
                    left.remove(cell)
                    piece.add(cell)
                pieces.append(set(normal(piece)))
            if rng.random() < 0.4:  # the same area in other shapes: often no answer
                area = len(free)
                pieces = [{(0, i) for i in range(n)} for n in [2] * (area // 2) + [1] * (area % 2)]
            found += self.check(board, pieces)
        self.assertGreater(found, 40)

    def test_notation(self):
        for board, piece, fits in [
                ("2;2", "0,1", 4),              # a blank column before the piece
                ("2;2", "0;1", 4),              # a blank row above it
                ("1,-3,1;1,-3,1", "1;1", 2),    # negative numbers widen a row
                ("2;2", "1,-4,1", 0)]:          # wider than the board, with a gap
            self.assertIn(f"Piece 1 fits {fits} times", run("-b", board, "-p", piece), (board, piece))

    def test_piece_wider_than_the_board_never_fits(self):
        out = run("-b", "2;2", "-p", "4", "-s")
        self.assertIn("Piece 1 fits 0 times", out)
        self.assertIn("No solution found", out)


class Readme(unittest.TestCase):
    def test_every_command_runs_and_the_solve_example_solves(self):
        solved = 0
        for line in (HERE / "README.tangram.md").read_text(encoding="utf-8").splitlines():
            match = re.match(r"python3? tangram\.py (-b .*)$", line)
            if not match:
                continue
            args = shlex.split(match.group(1))
            out = run(*args)
            if "-s" in args:
                self.assertIn("Solution found", out)
                solved += 1
        self.assertEqual(solved, 1)


class BadInput(unittest.TestCase):
    def refused(self, *args):
        """The message the script stops with: no traceback, exit code 2."""
        done = subprocess.run([sys.executable, str(HERE / "tangram.py"), *args],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        return done.stderr

    def test_each_kind_of_bad_input_says_what_is_wrong(self):
        for board, pieces, message in [
            ("", ["1"], "The board is empty."),
            ("0", ["1"], "The board has no squares to cover."),
            ("...", ["1"], "The board has no squares to cover."),
            ("x", ["1"], "The board: 'x' is not a number."),
            ("#2", ["1"], "The board: '#2' is not a number."),
            ("1_0", ["1"], "The board: '1_0' is not a number."),
            ("\u0662", ["1"], "is not a number."),
            ("2,,2", ["1"], "The board: a number is missing next to a comma."),
            ("999999999", ["1"], "The board is wider than 100 squares."),
            ("9" * 5000, ["1"], "The board is wider than 100 squares."),
            (";".join("1" * 101), ["1"], "The board has more than 100 rows."),
            ("2", [""], "Piece 1 is empty."),
            ("2", ["2", ""], "Piece 2 is empty."),
            ("2", ["0"], "Piece 1 has no squares."),
            ("3", ["x", "2"], "Piece 1: 'x' is not a number."),
            ("2", ["2", "x"], "Piece 2: 'x' is not a number."),
            ("2", ["1e3"], "Piece 1: '1e3' is not a number."),
            ("2", ["999999999"], "Piece 1 is wider than 100 squares."),
            ("60", ["1"] * 53, "There are more than 52 pieces."),
        ]:
            with self.subTest(board=board[:20], pieces=pieces[:3]):
                self.assertIn(message, self.refused("-b", board, "-p", *pieces, "-s"))

    def test_text_is_read_as_typed(self):
        for zero in ["0", "00", "+0", "-0"]:              # each one blank square
            with self.subTest(zero=zero):
                self.assertIn("No solution", run("-b", f"1,{zero},1", "-p", "2", "-s"))
        self.assertIn("Board:", run("-b", "2\x1c", "-p", "2"))       # no crash
        self.assertIn("is not a number.", self.refused("-b", "1\\2", "-p", "1"))
        # every -p counts, not only the last
        self.assertIn("Solution found", run("-b", "4", "-p", "2", "-p", "2", "-s"))
        self.assertIn("Solution found", run("-b", "\\-1,2", "-p", "\\-1,2", "-s"))

    def test_the_largest_that_is_taken(self):
        self.assertIn("fits", run("-b", "52", "-p", *["1"] * 52, "-s"))
        self.assertIn("Board:", run("-b", "100", "-p", "100"))


if __name__ == "__main__":
    unittest.main()

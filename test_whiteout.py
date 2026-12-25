import itertools
import random
import subprocess
import sys
import unittest
from pathlib import Path

import whiteout

HERE = Path(__file__).parent


def brute_force(grid):
    """The shortest set of toggles, first in reading order, by trying them all."""
    cells = [(r, c) for r in range(len(grid)) for c in range(len(grid[0]))]
    for count in range(len(cells) + 1):
        for steps in itertools.combinations(cells, count):
            current = grid
            for r, c in steps:
                current = whiteout.toggle_cell(current, r, c)
            if whiteout.is_solved(current):
                return list(steps)
    return None


def grids(rows, cols):
    for bits in range(1 << rows * cols):
        yield [[bool(bits >> (r * cols + c) & 1) for c in range(cols)] for r in range(rows)]


class Solve(unittest.TestCase):
    def test_same_answer_as_trying_everything(self):
        shapes = [(r, c) for r in range(1, 10) for c in range(1, 10) if r * c <= 9]
        for rows, cols in shapes:
            for grid in grids(rows, cols):
                self.assertEqual(whiteout.solve_grid(grid), brute_force(grid), grid)

    def test_larger_grids_sampled(self):
        rng = random.Random(1)
        for rows, cols in [(3, 4), (4, 3), (4, 4), (2, 7), (5, 3), (3, 5)]:
            for _ in range(8):
                grid = [[rng.random() < 0.5 for _ in range(cols)] for _ in range(rows)]
                self.assertEqual(whiteout.solve_grid(grid), brute_force(grid), grid)

    def test_solved_grid_takes_no_steps(self):
        self.assertEqual(whiteout.solve_grid(whiteout.parse_grid("TT,TT")), [])

    def test_five_by_five(self):
        grid = whiteout.parse_grid(",".join(["FFFFF"] * 5))
        steps = whiteout.solve_grid(grid)
        self.assertEqual(len(steps), 15)  # the known answer for Lights Out
        for r, c in steps:
            grid = whiteout.toggle_cell(grid, r, c)
        self.assertTrue(whiteout.is_solved(grid))

    def test_large_grid_answer_works(self):
        rng = random.Random(2)
        start = [[True] * 30 for _ in range(40)]
        for _ in range(200):
            start = whiteout.toggle_cell(start, rng.randrange(40), rng.randrange(30))
        grid = start
        for r, c in whiteout.solve_grid(start):
            grid = whiteout.toggle_cell(grid, r, c)
        self.assertTrue(whiteout.is_solved(grid))

    def test_nearly_solved_grid_with_too_many_answers_to_compare(self):
        for steps in ([(0, 0)], [(3, 4), (20, 7)]):
            grid = [[True] * 39 for _ in range(39)]
            for r, c in steps:
                grid = whiteout.toggle_cell(grid, r, c)
            self.assertEqual(whiteout.solve_grid(grid), steps)

    def test_too_many_answers_is_refused(self):
        saved = whiteout.MAX_FREE
        whiteout.MAX_FREE = 1
        try:
            with self.assertRaises(ValueError):
                whiteout.solve_grid([[False] * 4 for _ in range(4)])
        finally:
            whiteout.MAX_FREE = saved


class CommandLine(unittest.TestCase):
    def run_it(self, grid):
        return subprocess.run([sys.executable, str(HERE / "whiteout.py"), grid, "--no-color"],
                              capture_output=True, text=True, encoding="utf-8", timeout=60).stdout

    def test_solved_grid_is_not_reported_unsolvable(self):
        out = self.run_it("TT,TT")
        self.assertIn("Solution found in 0 steps", out)
        self.assertNotIn("No solution", out)

    def test_unsolvable_grid(self):
        self.assertIn("No solution found", self.run_it("FT"))


if __name__ == "__main__":
    unittest.main()

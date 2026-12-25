import sys
import argparse

# ANSI color codes
RED = '\033[91m'
GREEN = '\033[92m'
YELLOW = '\033[93m'
CYAN = '\033[96m'
RESET = '\033[0m'
BOLD = '\033[1m'
HIGHLIGHT = '\033[7m'

def parse_grid(grid_string):
    """Convert input string to a grid of booleans using comma-delimited rows"""
    rows = grid_string.strip().split(',')
    grid = []
    
    for row_str in rows:
        row = []
        row_str = row_str.strip()
        for char in row_str:
            if char.lower() in ['t', '1']:
                row.append(True)
            elif char.lower() in ['f', '0']:
                row.append(False)
            elif not char.isspace():  # Ignore whitespace
                raise ValueError(f"Invalid character: {char}. Use T/F or 1/0")
        if row:  # Only add non-empty rows
            grid.append(row)
    
    # Validate grid
    if not grid:
        raise ValueError("Grid cannot be empty")
    
    # Check that all rows have the same length
    width = len(grid[0])
    if any(len(row) != width for row in grid):
        raise ValueError("All rows must have the same length")
    
    return grid

def toggle_cell(grid, row, col):
    """Toggle a cell and its adjacent cells"""
    rows, cols = len(grid), len(grid[0])
    new_grid = [row[:] for row in grid]
    
    # Toggle the cell itself
    new_grid[row][col] = not new_grid[row][col]
    
    # Toggle adjacent cells (up, down, left, right)
    directions = [(0, 1), (1, 0), (0, -1), (-1, 0)]
    for dr, dc in directions:
        nr, nc = row + dr, col + dc
        if 0 <= nr < rows and 0 <= nc < cols:
            new_grid[nr][nc] = not new_grid[nr][nc]
    
    return new_grid

def is_solved(grid):
    """Check if all cells are True"""
    return all(all(cell for cell in row) for row in grid)

# Pressing a cell twice does nothing and order does not matter, so an answer is
# a set of cells. Choose the presses in the first row and every later row is
# forced: the cell above each one is still F exactly when it must be pressed.
# That leaves only the last row to satisfy, one linear equation per column, so
# nothing has to be searched move by move.

# Each column of choice left free by those equations doubles the answers to
# compare. 20 is about a million: several seconds, more on a long grid.
MAX_FREE = 20

def chase(grid):
    """Every row's presses in terms of the first row's.

    Returns (presses, last_row): presses[r][c] is a bit mask over the first
    row's cells plus a constant in the top bit, and last_row holds one such
    mask per column that must come out as zero.
    """
    rows, cols = len(grid), len(grid[0])
    one = 1 << cols
    above = [0] * cols
    presses = [[1 << c for c in range(cols)]]

    def still_off(r, above, row):
        """What is left unlit in row r once it and the row above are pressed."""
        off = []
        for c in range(cols):
            value = (0 if grid[r][c] else one) ^ above[c] ^ row[c]
            if c > 0:
                value ^= row[c - 1]
            if c + 1 < cols:
                value ^= row[c + 1]
            off.append(value)
        return off

    for r in range(rows):
        off = still_off(r, above, presses[r])
        above = presses[r]
        if r + 1 < rows:
            presses.append(off)
    return presses, off

def first_rows(equations, cols):
    """All first rows satisfying the equations, as (one answer, free directions)."""
    pivots = {}  # pivot column -> its equation, holding no other pivot column
    for equation in equations:
        for column, pivot in pivots.items():
            if equation >> column & 1:
                equation ^= pivot
        unknowns = equation & ((1 << cols) - 1)
        if not unknowns:
            if equation:
                return None  # 0 = 1
            continue
        column = unknowns.bit_length() - 1
        for other in pivots:
            if pivots[other] >> column & 1:
                pivots[other] ^= equation
        pivots[column] = equation

    answer = sum(1 << c for c, pivot in pivots.items() if pivot >> cols & 1)
    free = []
    for column in range(cols):
        if column not in pivots:
            free.append((1 << column) |
                        sum(1 << c for c, pivot in pivots.items() if pivot >> column & 1))
    return answer, free

def up_to_two_steps(grid):
    """The first answer of at most two toggles, fewest first, or None."""
    rows, cols = len(grid), len(grid[0])
    off = sum(1 << (r * cols + c) for r in range(rows) for c in range(cols) if not grid[r][c])
    if not off:
        return []
    changes = []
    for r in range(rows):
        for c in range(cols):
            near = [(r, c), (r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)]
            changes.append(sum(1 << (i * cols + j) for i, j in near
                               if 0 <= i < rows and 0 <= j < cols))
    where = {change: index for index, change in enumerate(changes)}
    if off in where:
        return [divmod(where[off], cols)]
    for first, change in enumerate(changes):
        second = where.get(off ^ change)
        if second is not None and second > first:
            return [divmod(first, cols), divmod(second, cols)]
    return None

def solve_grid(grid):
    """Find the minimum steps to make all cells True.

    Returns the cells to toggle in reading order (empty if already solved), or
    None if no set of toggles works. Among equally short answers, the first in
    reading order.
    """
    given = grid
    # Work across the shorter side, which bounds the number of unknowns.
    flipped = len(grid[0]) > len(grid)
    if flipped:
        grid = [list(column) for column in zip(*grid)]
    cols = len(grid[0])

    presses, last_row = chase(grid)
    found = first_rows(last_row, cols)
    if found is None:
        return None
    first, free = found
    if len(free) > MAX_FREE:
        short = up_to_two_steps(given)
        if short is not None:
            return short
        raise ValueError(f"2^{len(free)} different answers to compare; the grid is too large")

    # An answer as one number, bit r * width + c for a press at (r, c) of the
    # grid as given, so that comparing a million of them stays quick.
    width = len(presses) if flipped else cols

    def as_bits(state):
        bits = 0
        for r, row in enumerate(presses):
            for c, mask in enumerate(row):
                if bin(mask & state).count("1") & 1:
                    bits |= 1 << (c * width + r if flipped else r * width + c)
        return bits

    answer = best = as_bits(first | 1 << cols)
    fewest = bin(best).count("1")
    changes = [as_bits(direction) for direction in free]
    for choice in range(1, 1 << len(free)):
        # Gray code: one free direction changes each time.
        answer ^= changes[(choice & -choice).bit_length() - 1]
        count = bin(answer).count("1")
        if count <= fewest:
            differ = answer ^ best
            # Of two equally short answers, keep the one first in reading order.
            if count < fewest or answer & differ & -differ:
                best, fewest = answer, count
    return [divmod(i, width) for i, bit in enumerate(reversed(bin(best)[2:])) if bit == "1"]

def print_grid(grid, highlight_row=None, highlight_col=None, use_colors=True):
    """Print the grid with spacious display"""
    rows, cols = len(grid), len(grid[0])
    
    # Top border
    print("╔" + "╦".join("═══" for _ in range(cols)) + "╗")
    
    for r, row in enumerate(grid):
        print("║", end="")
        for c, cell in enumerate(row):
            # Determine cell content
            if cell:
                cell_content = " T "
            else:
                cell_content = " F "
            
            # Apply formatting based on settings
            if use_colors:
                if cell:
                    cell_str = GREEN + cell_content + RESET
                else:
                    cell_str = RED + cell_content + RESET
                
                if r == highlight_row and c == highlight_col:
                    cell_str = HIGHLIGHT + BOLD + cell_str + RESET
            else:
                # No colors mode - use asterisks to highlight
                if r == highlight_row and c == highlight_col:
                    cell_str = f"*{cell_content[1]}*"
                else:
                    cell_str = cell_content
                    
            print(cell_str, end="║")
        print()
        
        # Row separator (except after last row)
        if r < rows - 1:
            print("╠" + "╬".join("═══" for _ in range(cols)) + "╣")
    
    # Bottom border
    print("╚" + "╩".join("═══" for _ in range(cols)) + "╝")

def main():
    parser = argparse.ArgumentParser(
        description='Grid Puzzle Solver',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
Examples:
  # Solve a 3x3 grid using T/F notation
  python puzzle_solver.py "TFF,TTF,TTT"

  # Solve a 3x3 grid using 1/0 notation
  python puzzle_solver.py "100,110,111"

  # Solve a 2x4 grid without colors
  python puzzle_solver.py "TFTF,FTFT" --no-color

  # Solve a 4x2 grid
  python puzzle_solver.py "TF,FT,TF,FT"

Input Format:
  - Use comma (,) to separate rows
  - Use T/F or 1/0 for cell values
  - All rows must have the same number of cells
  - No spaces between characters in a row
        ''')
    parser.add_argument('grid', help='Grid of T/F or 1/0 with rows separated by commas')
    parser.add_argument('--no-color', action='store_true', help='Disable color output and use asterisks (*) to highlight moves')
    
    # Check if no arguments or --help
    if len(sys.argv) == 1:
        parser.print_help()
        return 0
    
    args = parser.parse_args()
    
    # Set color flag
    use_colors = not args.no_color
    
    # Disable colors if requested
    global GREEN, RED, YELLOW, CYAN, RESET, BOLD, HIGHLIGHT
    if not use_colors:
        GREEN = RED = YELLOW = CYAN = RESET = BOLD = HIGHLIGHT = ''
    
    try:
        grid = parse_grid(args.grid)
        rows, cols = len(grid), len(grid[0])
    except ValueError as e:
        print(f"{RED if use_colors else ''}Error: {e}{RESET if use_colors else ''}")
        return 1
    
    print(f"{CYAN if use_colors else ''}Initial grid ({rows}x{cols}):{RESET if use_colors else ''}")
    print_grid(grid, use_colors=use_colors)
    
    try:
        solution = solve_grid(grid)
    except ValueError as e:
        print(f"{RED if use_colors else ''}Error: {e}{RESET if use_colors else ''}")
        return 1
    
    if solution is not None:
        print(f"\n{CYAN if use_colors else ''}Solution found in {len(solution)} steps:{RESET if use_colors else ''}")
        current = grid
        for i, (r, c) in enumerate(solution):
            print(f"\n{YELLOW if use_colors else ''}Step {i+1}: Toggle cell at position ({r}, {c}){RESET if use_colors else ''}")
            current = toggle_cell(current, r, c)
            print_grid(current, r, c, use_colors=use_colors)
    else:
        print(f"\n{RED if use_colors else ''}No solution found.{RESET if use_colors else ''}")
    
    return 0

if __name__ == "__main__":
    sys.exit(main())

import sys
import argparse
from collections import deque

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

def grid_to_key(grid):
    """Convert grid to a tuple for use as dictionary key"""
    return tuple(tuple(row) for row in grid)

def solve_grid(grid):
    """Find the minimum steps to make all cells True"""
    queue = deque([(grid, [])])
    visited = {grid_to_key(grid)}
    
    while queue:
        current_grid, steps = queue.popleft()
        
        if is_solved(current_grid):
            return steps
        
        rows, cols = len(current_grid), len(current_grid[0])
        for r in range(rows):
            for c in range(cols):
                new_grid = toggle_cell(current_grid, r, c)
                new_key = grid_to_key(new_grid)
                
                if new_key not in visited:
                    visited.add(new_key)
                    new_steps = steps + [(r, c)]
                    queue.append((new_grid, new_steps))
    
    return None  # No solution found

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
    
    solution = solve_grid(grid)
    
    if solution:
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

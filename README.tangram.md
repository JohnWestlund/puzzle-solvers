# Tangram Puzzle Solver

The `tangram.py` script is a command-line tool designed to solve gridlike tangram puzzles by fitting "Tetris" style pieces into the board.

If a board and pieces are defined the script defaults to showing which pieces are the most constrained (e.g. orders the pieces based on the number of possible positions they fit on the board).

When asked to solve the script provides the first solution it finds.

## Features

- Parse board and piece definitions from command line inputs.
- Order pieces based on number of possible board positions.
- Visualize the board and pieces.
- Check if the puzzle is solvable.
- Enable color coding for the pieces.
- Increase verbosity for detailed output.

## Usage

```
python tangram.py --board <board definition>
```

### Arguments

- `-b, --board`: The board definition string (required).
- `-p, --pieces`: The piece definition strings (optional, can be multiple).
- `-v`: Increase verbosity level (optional).
- `-s, --solve`: Check if the puzzle is solvable. Prints first solution only.  (optional).
- `-c, --color`: Enable color coding for the pieces (optional).

## Example Commands

### Step 1: Define the Board

A board definition is comprised of a string that is made of on one or more rows seperated by "."s or ";" (either is valid for breaking a row definition)

A row is defined using the numbers. For the purposed of printing the board and row definition a 0 indicates a single unusable space, a 1 indicates a single usable space. In the board string definition cells are separated using ","s.

Multiple valid cells in a row can be specified using a value > than 1. (e.g. 2 would translated to 1 1)

```
python3 tangram.py -b "0,0,0,0,2;0,0,0,0,2;0,0,0,3,4;10;10;0,2,0,0,0,2"
Board:
+---------------------+
| _ _ _ _ # # _ _ _ _ |
| _ _ _ _ # # _ _ _ _ |
| _ _ _ # # # # # # # |
| # # # # # # # # # # |
| # # # # # # # # # # |
| _ # # _ _ _ # # _ _ |
+---------------------+
```

#### Use Negative Numbers to specify unusable cells

Negative numbers can be used like positive numbers to specify multiple unusable cells in a row.

```
python3 tangram.py -b "0,0,0,0,2;-4,2;-3,4;10;10;0,2,-4,2"
```

However, if the first value in a board definition is negative it needs to be escaped with a \:

```
python3 tangram.py -b "\-4,2;-4,2;-3,4;10;10;0,2,-4,2"
Board:
+---------------------+
| _ _ _ _ # # _ _ _ _ |
| _ _ _ _ # # _ _ _ _ |
| _ _ _ # # # # _ _ _ |
| # # # # # # # # # # |
| # # # # # # # # # # |
| _ # # _ _ _ _ # # _ |
+---------------------+
```

#### Step 2: Add Pieces

```sh
python tangram.py -b "0,0,0,0,2;0,0,0,0,2;0,0,0,3,4;9,1;9,1;0,2,0,0,0,2" -p "0,0,1;3" "3;0,1" "1;2;1" "1;1;2" "2;2;0,1" "2;1" "2;2" "0,1;0,1;2" "2" "1"
```



This command adds multiple pieces to the board definition.

#### Step 3: Increase Verbosity

```sh
python tangram.py -b "0,0,0,0,2;0,0,0,0,2;0,0,0,3,4;9,1;9,1;0,2,0,0,0,2" -p "0,0,1;3" "3;0,1" "1;2;1" "1;1;2" "2;2;0,1" "2;1" "2;2" "0,1;0,1;2" "2" "1" -v
```



This command increases the verbosity level, providing more detailed output.

#### Step 4: Enable Color Coding

```sh
python tangram.py -b "0,0,0,0,2;0,0,0,0,2;0,0,0,3,4;9,1;9,1;0,2,0,0,0,2" -p "0,0,1;3" "3;0,1" "1;2;1" "1;1;2" "2;2;0,1" "2;1" "2;2" "0,1;0,1;2" "2" "1" -v -c
```



This command enables color coding for the pieces.

#### Step 5: Check Solvability

```sh
python tangram.py -b "0,0,0,0,2;0,0,0,0,2;0,0,0,3,4;9,1;9,1;0,2,0,0,0,2" -p "0,0,1;3" "3;0,1" "1;2;1" "1;1;2" "2;2;0,1" "2;1" "2;2" "0,1;0,1;2" "2" "1" -v -c -s
```



This command checks if the puzzle is solvable by comparing the number of 1s in the board and pieces.



This command uses negative numbers to indicate segments of zeros, simplifying the board and piece definitions.

## Detailed Description

### Board and Piece Definitions

The board and pieces are defined using a string format where:
- Numbers represent the length of segments of ones.
- Commas separate different segments within a row.
- Periods separate different rows.
- Negative numbers represent segments of zeros.

For example:
- `"10"` defines a single row with 10 ones.
- `"5,5"` defines a single row with two segments of 5 ones each.
- `"3,3,4"` defines a single row with three segments of 3, 3, and 4 ones.
- `"-4,2"` defines a row with 4 zeros followed by 2 ones.

### Verbosity Levels

The verbosity level can be increased by adding the `-v` flag. Higher verbosity levels provide more detailed output, useful for debugging and understanding the internal workings of the script.

### Color Coding

The `-c` flag enables color coding for the pieces, making it easier to visualize the placement of different pieces on the board.

### Solvability Check

The `-s` flag checks if the puzzle is solvable by comparing the number of 1s in the board and pieces. If the numbers do not match, the script will output an error message.

## Example Output

### Basic Output

```sh
python tangram.py -b "0,0,0,0,2;0,0,0,0,2;0,0,0,3,4;9,1;9,1;0,2,0,0,0,2"
```

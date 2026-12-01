"""Old entry point, kept so existing commands work: see puzzlesolvers.tiling."""
import sys

from puzzlesolvers.cli import tiling_main

if __name__ == "__main__":
    sys.exit(tiling_main(prog="tangram.py"))

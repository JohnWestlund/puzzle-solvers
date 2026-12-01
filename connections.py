"""Old entry point, kept so existing commands work: see puzzlesolvers.numberlink."""
import sys

from puzzlesolvers.cli import numberlink_main

if __name__ == "__main__":
    sys.exit(numberlink_main(prog="connections.py"))

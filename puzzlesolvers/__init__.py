"""puzzle-solvers: solve, check, rate and generate grid puzzles.

One small library with a shared core:

* ``gridfmt``     the run-length grid text format every puzzle reads and writes
* ``core``        search statistics and difficulty ratings shared by every puzzle
* ``exact_cover`` Algorithm X with column capacities (the engine behind tiling)
* ``tiling``      polyomino tiling (the old tangram.py), with rotation/reflection
* ``numberlink``  Numberlink / Flow paths (the old connections.py)
* ``starbattle``  Star Battle, on the exact cover engine

Every puzzle type offers the same methods: ``from_text`` / ``to_text``,
``solutions(limit)``, ``solve()``, ``count(limit)``, ``check(solution)``,
``rate()`` and a module-level ``generate(rng, ...)``.
"""

from .core import Rating, SearchBudgetExceeded, SearchStats, ramp
from .exact_cover import ExactCover
from .numberlink import Numberlink
from .starbattle import StarBattle
from .tiling import Piece, Tiling

__all__ = ["ExactCover", "Numberlink", "Piece", "Rating", "SearchBudgetExceeded", "SearchStats",
           "StarBattle", "Tiling", "ramp"]

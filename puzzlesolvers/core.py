"""Pieces every puzzle type shares: search statistics and difficulty ratings."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Iterable, Protocol, Sequence, TypeVar


class SearchBudgetExceeded(RuntimeError):
    """The search visited more states than ``SearchStats.max_nodes`` allows."""


@dataclass
class SearchStats:
    """Counters a solver fills in while it searches.

    nodes            search states visited
    guesses          decision points that had more than one live option
    max_guess_depth  most guesses stacked on one branch (0 = solved by
                     propagation and forced moves alone)
    solutions        solutions found before the search stopped
    """

    nodes: int = 0
    guesses: int = 0
    max_guess_depth: int = 0
    solutions: int = 0
    max_nodes: int | None = None   # raise SearchBudgetExceeded past this

    def visit(self, guess_depth: int) -> None:
        self.nodes += 1
        if self.max_nodes is not None and self.nodes > self.max_nodes:
            raise SearchBudgetExceeded(self.nodes)
        if guess_depth > self.max_guess_depth:
            self.max_guess_depth = guess_depth


@dataclass(frozen=True)
class Rating:
    """How hard an instance is to solve, measured on the solver's own search.

    ``score`` is a heuristic for ordering puzzles of one type (a ramp), not an
    absolute scale across types: log2 of the states searched plus two points
    for every guess that had to be stacked on another.
    """

    solvable: bool
    unique: bool
    nodes: int
    guesses: int
    max_guess_depth: int
    size: int
    score: float = field(init=False)

    def __post_init__(self) -> None:
        score = math.log2(1 + self.nodes) + 2 * self.max_guess_depth
        object.__setattr__(self, "score", round(score, 2))

    @classmethod
    def from_stats(cls, stats: SearchStats, size: int) -> "Rating":
        return cls(solvable=stats.solutions > 0, unique=stats.solutions == 1,
                   nodes=stats.nodes, guesses=stats.guesses,
                   max_guess_depth=stats.max_guess_depth, size=size)


def is_cell(value) -> bool:
    """Whether a value from a solution is a grid cell: a pair of whole numbers."""
    return (isinstance(value, (tuple, list)) and len(value) == 2
            and all(isinstance(v, int) and not isinstance(v, bool) for v in value))


class Puzzle(Protocol):
    """The interface every puzzle type implements."""

    def solutions(self, limit: int | None = None,
                  stats: SearchStats | None = None) -> Iterable: ...

    def check(self, solution) -> list[str]: ...

    def rate(self) -> Rating: ...

    def to_text(self) -> str: ...


P = TypeVar("P", bound=Puzzle)


def ramp(puzzles: Sequence[P]) -> list[P]:
    """Order puzzles from easiest to hardest by their rating score."""
    return sorted(puzzles, key=lambda p: p.rate().score)

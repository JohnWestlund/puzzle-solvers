"""Algorithm X (Knuth) with column capacities.

A problem is a list of rows; each row is the set of columns it covers.

* A **primary** column must be covered exactly ``need`` times (usually 1).
* A **secondary** column may be covered at most ``capacity`` times.

Capacities let one column stand for "use 3 copies of this piece" without the
search finding the same answer once per ordering of identical copies: after a
row has been tried for a column it is excluded from that column's later
branches, so every solution is produced exactly once.

The column with the least slack (live rows minus need) is branched on first,
which is Knuth's minimum-remaining-values rule; slack below zero is a dead end.
Pass ``rng`` to try rows in random order (for generating random answers).
"""

from __future__ import annotations

import random
from typing import Hashable, Iterator, Mapping, Sequence

from .core import SearchStats


class ExactCover:
    def __init__(self, rows: Sequence[Sequence[Hashable]],
                 primary: Mapping[Hashable, int],
                 secondary: Mapping[Hashable, int] | None = None):
        secondary = dict(secondary or {})
        overlap = set(primary) & set(secondary)
        if overlap:
            raise ValueError(f"columns both primary and secondary: {overlap}")
        self.rows = [tuple(dict.fromkeys(r)) for r in rows]
        self.primary = dict(primary)
        self.secondary = secondary
        known = set(primary) | set(secondary)
        for i, row in enumerate(self.rows):
            unknown = set(row) - known
            if unknown:
                raise ValueError(f"row {i} covers undeclared columns {unknown}")
        self._order = {c: i for i, c in enumerate(list(primary) + list(secondary))}

    def solutions(self, limit: int | None = None,
                  stats: SearchStats | None = None,
                  rng: random.Random | None = None) -> Iterator[list[int]]:
        """Yield solutions as lists of row indices, at most ``limit`` of them."""
        stats = stats if stats is not None else SearchStats()
        rows = self.rows
        X: dict = {c: set() for c in self._order}
        for r, cols in enumerate(rows):
            for c in cols:
                X[c].add(r)
        need = {**self.primary, **self.secondary}
        open_primary = {c for c, n in self.primary.items() if n > 0}
        order = self._order
        chosen: list[int] = []

        def hide(r: int) -> None:
            for c in rows[r]:
                X[c].discard(r)

        def unhide(r: int) -> None:
            for c in rows[r]:
                X[c].add(r)

        # Columns that start full (need 0) forbid every row that covers them.
        for c, n in need.items():
            if n <= 0:
                for r in list(X[c]):
                    hide(r)

        def select(r: int):
            hide(r)
            hidden: list[int] = []
            closed: list = []
            for c in rows[r]:
                need[c] -= 1
                if need[c] == 0:
                    for i in list(X[c]):
                        hide(i)
                        hidden.append(i)
                    if c in open_primary:
                        open_primary.discard(c)
                        closed.append(c)
            return hidden, closed

        def deselect(r: int, hidden: list[int], closed: list) -> None:
            for i in reversed(hidden):
                unhide(i)
            open_primary.update(closed)
            for c in rows[r]:
                need[c] += 1
            unhide(r)

        found = 0

        def search(depth: int) -> Iterator[list[int]]:
            nonlocal found
            stats.visit(depth)
            if not open_primary:
                found += 1
                stats.solutions += 1
                yield sorted(chosen)
                return
            col = min(open_primary, key=lambda c: (len(X[c]) - need[c], order[c]))
            if len(X[col]) < need[col]:
                return
            candidates = sorted(X[col])
            if rng is not None:
                rng.shuffle(candidates)
            branching = len(candidates) > 1
            if branching:
                stats.guesses += 1
            excluded: list[int] = []
            for r in candidates:
                if r not in X[col]:
                    continue
                hidden, closed = select(r)
                chosen.append(r)
                yield from search(depth + 1 if branching else depth)
                chosen.pop()
                deselect(r, hidden, closed)
                if limit is not None and found >= limit:
                    break
                hide(r)               # later branches: solutions without r
                excluded.append(r)
                if len(X[col]) < need[col]:
                    break
            for r in reversed(excluded):
                unhide(r)

        for solution in search(0):
            yield solution
            if limit is not None and found >= limit:
                return

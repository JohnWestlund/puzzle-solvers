"""Turning "exactly k of these" into clauses, for SAT models and proofs."""

from __future__ import annotations


class CNF:
    """A growing list of clauses over variables numbered from 1."""

    def __init__(self, n_vars: int = 0):
        self.n_vars = n_vars
        self.clauses: list[list[int]] = []

    def new_var(self) -> int:
        self.n_vars += 1
        return self.n_vars

    def count(self, lits: list[int], at_least: int, at_most: int) -> None:
        """Between ``at_least`` and ``at_most`` of ``lits`` are true.

        A sequential counter: row i holds "at least j of the first i are
        true" for j up to ``at_most + 1``, defined in both directions so that
        the extra variables are fixed by the choice of ``lits``.
        """
        if at_least > len(lits) or at_least > at_most:
            self.clauses.append([])
            return
        add = self.clauses.append
        if at_most == 1 and len(lits) <= 6:
            if at_least:
                add(list(lits))
            for i, a in enumerate(lits):
                for b in lits[i + 1:]:
                    add([-a, -b])
            return
        row: list[int] = []
        for i, x in enumerate(lits):
            new = []
            for j in range(min(i + 1, at_most + 1)):
                v = self.new_var()
                kept = row[j] if j < len(row) else None     # already j+1 before x
                below = row[j - 1] if j else None           # j before x (or j == 0)
                if kept is not None:
                    add([-kept, v])
                add([-x, v] if j == 0 else [-x, -below, v])
                add([-v, x] if kept is None else [-v, kept, x])
                if j:
                    add([-v, below] if kept is None else [-v, kept, below])
                new.append(v)
            row = new
        if at_least:
            add([row[at_least - 1]])
        if len(row) > at_most:
            add([-row[at_most]])

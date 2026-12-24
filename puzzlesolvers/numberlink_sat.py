"""SAT backend for Numberlink (needs the optional ``python-sat`` package).

The model has one boolean per edge between neighbouring open cells ("a path
uses this edge") and one per (cell, label) ("this cell belongs to that
path"):

* an endpoint has exactly one edge and its own label
* any other cell has two edges (or, without ``fill``, two or none)
* a used edge joins two cells of the same label
* a cell has at most one label (exactly one with ``fill``)

Those rules still allow closed loops that touch no endpoint. Loops are cut
off lazily: whenever the solver returns one, a clause forbidding it is added
and the solver is asked again. A loop is never part of a solution, so no
solution is lost.

A solution is exactly its set of used edges, so solutions are enumerated by
forbidding each edge set once found. That matches the search backend, which
also counts distinct paths.
"""

from __future__ import annotations

from typing import Iterator

from . import cdcl
from .core import SearchBudgetExceeded, SearchStats

try:                                    # optional extra: pip install .[sat]
    from pysat.solvers import Solver as _Solver
    from pysolvers import error as _SolverError
except ImportError:                     # pragma: no cover - depends on install
    _Solver = None

#: The SAT engine used. Fixed so that results repeat from run to run.
ENGINE = "cadical153"


def available() -> bool:
    """Whether python-sat is installed."""
    return _Solver is not None


def solver(clauses, engine: str | None = None):
    """A SAT solver holding ``clauses``: python-sat's, or with
    ``engine="builtin"`` the much slower :mod:`puzzlesolvers.cdcl`."""
    if engine == "builtin":
        return cdcl.Solver(bootstrap_with=clauses)
    if _Solver is None:
        raise ImportError("the SAT backend needs python-sat: pip install python-sat")
    return _Solver(name=ENGINE, bootstrap_with=clauses)


# what a solver raises on Ctrl-C (the built-in one raises KeyboardInterrupt itself)
_Errors = () if _Solver is None else (_SolverError,)


class Model:
    """The CNF for one puzzle. Variables are numbered from 1.

    edges[i]   the pair of cell indices joined by variable i + 1
    clauses    the rules above, without any loop or blocking clauses
    """

    def __init__(self, puzzle):
        w, h = puzzle.width, puzzle.height
        self.puzzle = puzzle
        self.labels = list(puzzle.pairs)
        walls = {y * w + x for x, y in puzzle.walls}
        self.cells = [i for i in range(w * h) if i not in walls]
        self.end_label: dict[int, int] = {}
        for k, label in enumerate(self.labels):
            for x, y in puzzle.pairs[label]:
                self.end_label[y * w + x] = k

        self.edges = puzzle.edges()
        self.n_vars = len(self.edges)
        self.at: dict[int, list[int]] = {i: [] for i in self.cells}
        for v, (i, j) in enumerate(self.edges, 1):
            self.at[i].append(v)
            self.at[j].append(v)

        self.clauses: list[list[int]] = []
        self._colour = {}
        for i in self.cells:
            self._colour[i] = [self._new_var() for _ in self.labels]
        self._add_colour_rules()
        self._add_degree_rules()
        self._add_edge_rules()
        if puzzle.fill:
            self._forbid_unit_loops()

    def _new_var(self) -> int:
        self.n_vars += 1
        return self.n_vars

    def _at_most_one(self, lits: list[int]) -> None:
        add = self.clauses.append
        if len(lits) <= 6:
            for i, a in enumerate(lits):
                for b in lits[i + 1:]:
                    add([-a, -b])
            return
        seen = self._new_var()          # sequential counter: "one of lits[:i+1]"
        add([-lits[0], seen])
        for lit in lits[1:-1]:
            nxt = self._new_var()
            add([-lit, nxt])
            add([-seen, nxt])
            add([-lit, -seen])
            seen = nxt
        add([-lits[-1], -seen])

    def _add_colour_rules(self) -> None:
        for i in self.cells:
            colours = self._colour[i]
            k = self.end_label.get(i)
            if k is not None:
                self.clauses.append([colours[k]])
            elif self.puzzle.fill:
                self.clauses.append(list(colours))
            self._at_most_one(colours)

    def _add_degree_rules(self) -> None:
        add = self.clauses.append
        for i in self.cells:
            es = self.at[i]
            if i in self.end_label:
                add(list(es))
                self._at_most_one(es)
                continue
            for a in range(len(es)):            # never three edges
                for b in range(a + 1, len(es)):
                    for c in range(b + 1, len(es)):
                        add([-es[a], -es[b], -es[c]])
            if self.puzzle.fill and len(es) < 2:
                add([])                         # a cell no path can cross
            for n, e in enumerate(es):
                others = es[:n] + es[n + 1:]
                if self.puzzle.fill:
                    add(others)                 # at least two
                else:
                    add([-e] + others)          # never exactly one

    def _add_edge_rules(self) -> None:
        for v, (i, j) in enumerate(self.edges, 1):
            for a, b in zip(self._colour[i], self._colour[j]):
                self.clauses.append([-v, -a, b])
                self.clauses.append([-v, a, -b])

    def _forbid_unit_loops(self) -> None:
        """Ban the commonest loop, around a 2x2 block, before solving."""
        w = self.puzzle.width
        index = {e: v for v, e in enumerate(self.edges, 1)}
        for i in self.cells:
            square = [index.get(e) for e in
                      ((i, i + 1), (i, i + w), (i + 1, i + w + 1), (i + w, i + w + 1))]
            if i % w < w - 1 and all(square):
                self.clauses.append([-v for v in square])

    def paths(self, used: set[int]) -> tuple[dict, list[list[int]]]:
        """Split a set of edge variables into (label -> path, leftover loops)."""
        nbrs: dict[int, list[tuple[int, int]]] = {}
        for v in sorted(used):
            i, j = self.edges[v - 1]
            nbrs.setdefault(i, []).append((j, v))
            nbrs.setdefault(j, []).append((i, v))
        w = self.puzzle.width
        left = set(used)

        def walk(start: int) -> tuple[list[int], list[int]]:
            cells, variables, cur = [start], [], start
            while True:
                for nxt, v in nbrs.get(cur, ()):
                    if v in left:
                        left.discard(v)
                        cells.append(nxt)
                        variables.append(v)
                        cur = nxt
                        break
                else:
                    return cells, variables

        out = {}
        for label in self.labels:
            (ax, ay), _ = self.puzzle.pairs[label]
            cells, _ = walk(ay * w + ax)
            out[label] = [(c % w, c // w) for c in cells]
        loops = []
        while left:
            loops.append(walk(self.edges[min(left) - 1][0])[1])
        return out, loops


def solutions(puzzle, limit: int | None = None,
              stats: SearchStats | None = None,
              shortcut: bool = True,
              engine: str | None = None) -> Iterator[dict]:
    """Yield distinct solutions of ``puzzle``, at most ``limit``.

    If ``stats`` is given, ``nodes`` counts SAT decisions, ``guesses`` counts
    conflicts and ``max_nodes`` limits the conflicts counted on that object.
    These are not comparable with the search backend's counters. ``shortcut=False`` skips the
    parity and edge-crossing tests and leaves everything to the SAT model (for cross-checks).
    """
    if engine != "builtin" and _Solver is None:
        raise ImportError("the SAT backend needs python-sat: pip install python-sat")
    stats = stats if stats is not None else SearchStats()
    if limit is not None and limit <= 0:
        return
    if shortcut and (not puzzle.parity_ok() or puzzle.rim_crossing()):
        return
    model = Model(puzzle)
    if any(not c for c in model.clauses):
        return                          # a cell with no way in: unsolvable
    budget = stats.max_nodes
    found = 0
    spent = [0, 0]                      # decisions, conflicts already counted
    with solver(model.clauses, engine) as sat:
        while True:
            try:
                if budget is None:
                    ok = sat.solve()
                else:
                    sat.conf_budget(max(1, budget - stats.guesses))
                    ok = sat.solve_limited()
            except _Errors as error:            # Ctrl-C arrives this way
                if "interrupt" in str(error).lower():
                    raise KeyboardInterrupt from error
                raise
            totals = sat.accum_stats() or {}
            decisions, conflicts = totals.get("decisions", 0), totals.get("conflicts", 0)
            stats.nodes += decisions - spent[0]
            stats.guesses += conflicts - spent[1]
            spent = [decisions, conflicts]
            if ok is None or (budget is not None and stats.guesses > budget):
                raise SearchBudgetExceeded(stats.guesses)
            if not ok:
                return
            n_edges = len(model.edges)
            used = {v for v in (sat.get_model() or []) if 0 < v <= n_edges}
            paths, loops = model.paths(used)
            if loops:
                for loop in loops:
                    sat.add_clause([-v for v in loop])
                continue
            found += 1
            stats.solutions += 1
            yield paths
            if limit is not None and found >= limit:
                return
            if not used:
                return                  # nothing to vary: the only answer
            sat.add_clause([-v for v in sorted(used)])

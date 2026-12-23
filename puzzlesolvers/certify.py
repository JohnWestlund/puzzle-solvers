"""Proofs that a puzzle's solution is the only one.

A certificate is a dictionary::

    {"encoding": 1, "cuts": [[v, ...], ...], "steps": [[lit, ...], ..., []]}

It is checked against the SAT model of the puzzle, which is rebuilt from the
puzzle itself (``numberlink_sat.Model``, ``Tiling.cnf`` or ``StarBattle.cnf``).
To that model are
added:

* **cuts** (Numberlink only): sets of edge variables that form closed loops.
  A path never closes a loop, so no solution uses all of them. The checker
  confirms that each set really is made of loops.
* **the blocking clause**: at least one edge (or piece placement, or star) of
  the claimed solution is *not* used. Any second solution would satisfy it.

``steps`` is a DRUP proof that all of this together cannot be satisfied, so no
second solution exists. Making a certificate uses python-sat when it is
installed and :mod:`puzzlesolvers.cdcl` when it is not (slower, longer proofs);
checking one (:func:`verify`) needs only the standard library.

What is trusted: that every solution of the puzzle satisfies the model built
here, and the checker in :mod:`puzzlesolvers.rup`. The solver that found the
proof is not trusted.
"""

from __future__ import annotations

from . import cdcl, numberlink_sat, rup
from .numberlink import Numberlink
from .starbattle import StarBattle
from .tiling import Tiling

ENCODING = 1
#: CaDiCaL 1.0.3 writes the shortest proofs of the engines that write any.
ENGINE = "cadical103"


def _model(puzzle, solution):
    """(clauses, the solution's variables, Numberlink's model or None)."""
    if isinstance(puzzle, Numberlink):
        model = numberlink_sat.Model(puzzle)
        index = {edge: v for v, edge in enumerate(model.edges, 1)}
        w = puzzle.width
        used = set()
        for path in solution.values():
            for (ax, ay), (bx, by) in zip(path, path[1:]):
                a, b = ay * w + ax, by * w + bx
                used.add(index[min(a, b), max(a, b)])
        return model.clauses, sorted(used), model
    if isinstance(puzzle, (Tiling, StarBattle)):
        clauses, _ = puzzle.cnf()
        return clauses, puzzle.placement_vars(solution), None
    raise TypeError(f"no certificates for {type(puzzle).__name__}")


def _loop_problem(model, cut) -> str | None:
    """None if ``cut`` is a set of edge variables made only of closed loops."""
    if (not isinstance(cut, list) or not cut or len(set(cut)) != len(cut)
            or not all(type(v) is int and 1 <= v <= len(model.edges) for v in cut)):
        return "is not a list of edge variables"
    degree: dict = {}
    for v in cut:
        for cell in model.edges[v - 1]:
            degree[cell] = degree.get(cell, 0) + 1
    if any(d != 2 for d in degree.values()):
        return "is not a closed loop"
    return None


def _solver(clauses):
    """A solver that records a proof."""
    if not numberlink_sat.available():
        return cdcl.Solver(bootstrap_with=clauses, with_proof=True)
    from pysat.solvers import Solver
    return Solver(name=ENGINE, bootstrap_with=clauses, with_proof=True)


def prove(puzzle, solution) -> dict:
    """A certificate that ``solution`` is the only one.

    Raises ValueError if the solution is wrong or not unique.
    """
    problems = puzzle.check(solution)
    if problems:
        raise ValueError(f"not a solution: {problems}")
    clauses, used, model = _model(puzzle, solution)
    formula = clauses + [[-v for v in used]]
    cuts: list[list[int]] = []
    while True:
        loops_forbidden = [[-v for v in cut] for cut in cuts]
        full = formula + loops_forbidden
        if any(not c for c in full):
            return {"encoding": ENCODING, "cuts": cuts, "steps": [[]]}
        with _solver(full) as sat:
            if sat.solve():
                if model is None:
                    raise ValueError("the solution is not unique")
                true = {v for v in sat.get_model() if 0 < v <= len(model.edges)}
                _, loops = model.paths(true)
                if not loops:
                    raise ValueError("the solution is not unique")
                cuts += [sorted(loop) for loop in loops]
                continue
            lines = sat.get_proof() or []
        steps = [[int(x) for x in line.split()[:-1]] for line in lines
                 if not line.startswith("d")]
        if not steps or steps[-1]:
            steps.append([])
        return {"encoding": ENCODING, "cuts": cuts, "steps": rup.trim(full, steps)}


def verify(puzzle, solution, certificate) -> list[str]:
    """Problems with the claim that ``solution`` is the only one ([] if none)."""
    problems = puzzle.check(solution)
    if problems:
        return problems
    try:
        if certificate["encoding"] != ENCODING:
            return [f"unknown proof encoding {certificate['encoding']!r}"]
        cuts, steps = certificate["cuts"], certificate["steps"]
        clauses, used, model = _model(puzzle, solution)
        for number, cut in enumerate(cuts, 1):
            why = "has no place here" if model is None else _loop_problem(model, cut)
            if why:
                return [f"cut {number} {why}"]
        for step in steps:
            if not all(type(x) is int and x for x in step):
                return ["a proof step is not a clause"]
        full = clauses + [[-v for v in used]] + [[-v for v in cut] for cut in cuts]
        rup.check(full, steps)
    except rup.ProofError as error:
        return [f"proof: {error}"]
    except (KeyError, TypeError) as error:
        return [f"malformed certificate: {error!r}"]
    return []

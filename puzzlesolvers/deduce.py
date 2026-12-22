"""Solving by deduction, with a proof that can be checked.

A puzzle is described as yes/no variables (an edge is used, a piece placement
is taken) under counting rules ("this cell has exactly two used edges"), plus
optional puzzle-specific rules. A variable is referred to by a *literal*:
``+v`` means variable v is true, ``-v`` that it is false (v counts from 1).

The method is the one a careful person uses:

1. **Propagate**: apply every rule that leaves only one choice.
2. **Look ahead**: for each undecided variable try a value and propagate. If
   that breaks a rule, the opposite value is proved. All values proved this
   way from the same position form one *round*; apply them together.
3. **Branch** only when a round proves nothing: take one variable both ways.

Because a round is computed from one position and applied at once, the number
of rounds and of deductions does not depend on how cells or variables are
numbered: rotating or mirroring a puzzle gives the same figures (as long as no
branching is needed).

The record of this, a tree of rounds and branches, is a proof. Finding it may
be slow; checking it (:func:`check`) only replays propagation, and a tree with
exactly one solved leaf proves that the solution is unique.
"""

from __future__ import annotations

from dataclasses import dataclass, field


class ProofError(ValueError):
    """A proof step that does not follow from the rules."""


class BudgetExceeded(RuntimeError):
    """More positions had to be examined than ``max_trials`` allows."""


class Rules:
    """Puzzle-specific rules beyond counting. The default adds nothing.

    A subclass may keep state; ``mark`` and ``undo`` must restore it.
    """

    def assigned_true(self, var: int, values: list[int]) -> list[int] | None:
        """``var`` just became true: literals that now follow, or None if a
        rule is broken. Must leave state unchanged when returning None."""
        return []

    def consistent(self, values: list[int]) -> bool:
        """A whole-position test, run once propagation has stopped. It must
        stay failed however more variables are decided."""
        return True

    def mark(self):
        return None

    def undo(self, mark) -> None:
        pass


@dataclass
class Model:
    """``groups``: (variables, allowed numbers of true ones) pairs."""

    n_vars: int
    groups: list
    rules: Rules = field(default_factory=Rules)


class _Position:
    def __init__(self, model: Model):
        self.n = model.n_vars
        self.rules = model.rules
        self.members = [tuple(vs) for vs, _ in model.groups]
        self.allowed = [tuple(sorted(set(a))) for _, a in model.groups]
        self.on = [0] * len(self.members)
        self.open = [len(vs) for vs in self.members]
        self.groups_of: list[list[int]] = [[] for _ in range(self.n + 1)]
        for g, vs in enumerate(self.members):
            for v in vs:
                self.groups_of[v].append(g)
        self.values = [0] * (self.n + 1)       # 0 undecided, 1 true, -1 false
        self.trail: list[int] = []

    def mark(self):
        return len(self.trail), self.rules.mark()

    def undo(self, mark) -> None:
        size, rules_mark = mark
        values, on, opened = self.values, self.on, self.open
        trail = self.trail
        while len(trail) > size:
            v = trail.pop()
            true = values[v] > 0
            values[v] = 0
            for g in self.groups_of[v]:
                opened[g] += 1
                if true:
                    on[g] -= 1
        self.rules.undo(rules_mark)

    def _group(self, g: int, queue: list[int]) -> bool:
        low, high = self.on[g], self.on[g] + self.open[g]
        first = last = None
        for a in self.allowed[g]:
            if low <= a <= high:
                if first is None:
                    first = a
                last = a
        if first is None:
            return False
        if self.open[g]:
            values = self.values
            if last == low:
                queue.extend(-v for v in self.members[g] if not values[v])
            elif first == high:
                queue.extend(v for v in self.members[g] if not values[v])
        return True

    def propagate(self, literals) -> bool:
        """Assert literals and everything that follows; False on a conflict.
        Undo to an earlier mark afterwards, whatever the result."""
        queue = list(literals)
        values, on, opened = self.values, self.on, self.open
        while queue:
            lit = queue.pop()
            v, sign = (lit, 1) if lit > 0 else (-lit, -1)
            if values[v]:
                if values[v] != sign:
                    return False
                continue
            values[v] = sign
            self.trail.append(v)
            groups = self.groups_of[v]
            for g in groups:
                opened[g] -= 1
                if sign > 0:
                    on[g] += 1
            for g in groups:
                if not self._group(g, queue):
                    return False
            if sign > 0:
                more = self.rules.assigned_true(v, values)
                if more is None:
                    return False
                queue.extend(more)
        return True

    def start(self) -> bool:
        queue: list[int] = []
        for g in range(len(self.members)):
            if not self._group(g, queue):
                return False
        return self.propagate(queue) and self.rules.consistent(self.values)

    def apply(self, literals) -> bool:
        return self.propagate(literals) and self.rules.consistent(self.values)

    def refutes(self, lit: int) -> bool:
        """Does assuming ``lit`` break a rule? The position is not changed."""
        mark = self.mark()
        ok = self.apply([lit])
        self.undo(mark)
        return not ok


@dataclass
class Result:
    """What :func:`solve` found.

    solutions   the true variables of each solution, at most ``limit``
    tree        the proof (complete only if fewer than ``limit`` were found)
    rounds      look-ahead rounds used, over the whole tree
    deductions  values proved by looking ahead
    branches    variables that had to be taken both ways
    depth       most branches stacked on one path
    effort      sum over productive rounds of candidates / deductions: how
                many things had to be tried per thing learnt
    undecided   variables still open when the first position stopped yielding
                to look-ahead (0 if propagation and look-ahead settle it all)
    """

    solutions: list
    tree: dict
    rounds: int = 0
    deductions: int = 0
    branches: int = 0
    depth: int = 0
    effort: float = 0.0
    undecided: int = 0


def _branch_variable(pos: _Position) -> int:
    """An undecided variable of the rule with the fewest of them left."""
    best = None
    for g, opened in enumerate(pos.open):
        if opened and (best is None or opened < pos.open[best]):
            best = g
    if best is not None:
        return next(v for v in pos.members[best] if not pos.values[v])
    return next(v for v in range(1, pos.n + 1) if not pos.values[v])


def solve(model: Model, limit: int = 2, max_trials: int | None = None,
          branch: bool = True) -> Result:
    """Find up to ``limit`` solutions and the proof of what was found.

    With ``branch=False`` it never guesses: it stops where look-ahead stops
    helping and reports how much is left in ``undecided``. That takes a
    polynomial number of trials, and the figures are unchanged by renumbering.
    """
    pos = _Position(model)
    result = Result(solutions=[], tree={})
    trials = 0

    def node(tree: dict, depth: int) -> None:
        nonlocal trials
        rounds = tree["rounds"] = []
        while True:
            values = pos.values
            undecided = [v for v in range(1, pos.n + 1) if not values[v]]
            if not undecided:
                tree["end"] = "solved"
                result.solutions.append([v for v in range(1, pos.n + 1) if values[v] > 0])
                return
            proved = []
            held = set()        # literals already known to survive propagation
            for v in undecided:
                for lit in (v, -v):
                    if lit in held:
                        continue
                    trials += 1
                    if max_trials is not None and trials > max_trials:
                        raise BudgetExceeded(trials)
                    mark = pos.mark()
                    if pos.apply([lit]):
                        # What this implied survives too: it implies no more.
                        held.update(u * values[u] for u in pos.trail[mark[0]:])
                    else:
                        proved.append(-lit)
                    pos.undo(mark)
            if not proved:
                if depth == 0:
                    result.undecided = len(undecided)
                if not branch:
                    tree["end"] = "stalled"
                    return
                break
            rounds.append(proved)
            result.rounds += 1
            result.deductions += len(proved)
            result.effort += len(undecided) / len(proved)
            if not pos.apply(proved):
                tree["end"] = "contradiction"
                return
        var = _branch_variable(pos)
        tree["branch"] = var
        result.branches += 1
        result.depth = max(result.depth, depth + 1)
        for key, lit in (("true", var), ("false", -var)):
            if len(result.solutions) >= limit:
                return
            child = tree[key] = {}
            mark = pos.mark()
            if pos.apply([lit]):
                node(child, depth + 1)
            else:
                child["rounds"], child["end"] = [], "contradiction"
            pos.undo(mark)

    if pos.start():
        node(result.tree, 0)
    else:
        result.tree = {"rounds": [], "end": "contradiction"}
    result.effort = round(result.effort, 2)
    return result


def check(model: Model, tree: dict) -> list[list[int]]:
    """Verify every step of a proof; return the solutions it arrives at.

    Raises :class:`ProofError` if any step does not follow. If it returns a
    list of one, the puzzle has exactly that solution.
    """
    pos = _Position(model)
    solutions: list[list[int]] = []

    def literal(lit) -> int:
        if type(lit) is not int or not 1 <= abs(lit) <= pos.n:
            raise ProofError(f"no such literal: {lit!r}")
        return lit

    def node(tree: dict, dead: bool) -> None:
        if not isinstance(tree, dict) or not isinstance(tree.get("rounds"), list):
            raise ProofError("malformed proof node")
        for proved in tree["rounds"]:
            if dead:
                raise ProofError("steps after a contradiction")
            for lit in proved:
                if not pos.refutes(-literal(lit)):
                    raise ProofError(f"literal {lit} is not proved")
            dead = not pos.apply(proved)
        end = tree.get("end")
        if end == "contradiction":
            if not dead:
                raise ProofError("claimed contradiction is not one")
        elif dead:
            raise ProofError("a contradiction was not reported")
        elif end == "solved":
            if not all(pos.values[1:]):
                raise ProofError("claimed solution leaves variables undecided")
            solutions.append([v for v in range(1, pos.n + 1) if pos.values[v] > 0])
        elif end is None and "branch" in tree:
            var = abs(literal(tree["branch"]))
            for key, lit in (("true", var), ("false", -var)):
                if key not in tree:
                    raise ProofError(f"branch on {var} is missing its {key} side")
                mark = pos.mark()
                node(tree[key], not pos.apply([lit]))
                pos.undo(mark)
        else:
            raise ProofError("proof node has no ending")

    try:
        node(tree, not pos.start())
    except (TypeError, KeyError, RecursionError) as error:
        raise ProofError(f"malformed proof: {error!r}") from None
    return solutions

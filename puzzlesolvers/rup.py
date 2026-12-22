"""Checking (and trimming) DRUP proofs that a set of clauses has no solution.

A clause is a list of non-zero integers: ``v`` means variable v is true,
``-v`` that it is false; the clause asks for at least one of them to hold. A
proof is a list of further clauses, each of which must follow from those
before it by *reverse unit propagation*: assuming all of its literals false
and following every forced choice runs into a contradiction. A proof whose
last clause is empty shows that nothing satisfies the original clauses.

This is the standard format SAT solvers write, and the check needs nothing but
propagation, so it does not trust whatever produced the proof.
"""

from __future__ import annotations


class ProofError(ValueError):
    """A clause in the proof does not follow."""


class _Database:
    """Clauses under unit propagation with two watched literals."""

    def __init__(self):
        self.clauses: list[list[int]] = []
        self.watches: dict[int, list[int]] = {}
        self.units: list[int] = []             # indices of one-literal clauses
        self.value: dict[int, int] = {}        # literal -> index of its reason
        self.trail: list[int] = []
        self.empty: int | None = None

    def add(self, clause: list[int]) -> int:
        index = len(self.clauses)
        clause = list(dict.fromkeys(clause))
        self.clauses.append(clause)
        if not clause:
            self.empty = index
        elif len(clause) == 1:
            self.units.append(index)
        else:
            for lit in clause[:2]:
                self.watches.setdefault(lit, []).append(index)
        return index

    def refute(self, assumed: list[int]):
        """Make ``assumed`` true and propagate. Returns the indices of the
        clauses that led to a contradiction, or None if none appeared."""
        value, trail, clauses, watches = self.value, self.trail, self.clauses, self.watches
        value.clear()
        trail.clear()

        def give(lit: int, reason) -> int | None:
            if lit in value:
                return None
            if -lit in value:
                return reason
            value[lit] = reason
            trail.append(lit)
            return None

        conflict = None
        for lit in assumed:
            if -lit in value:
                return []               # the clause holds both v and -v
            give(lit, None)
        for index in self.units:
            lit = clauses[index][0]
            if -lit in value:
                conflict = index
                break
            give(lit, index)
        if self.empty is not None:
            return [self.empty]

        head = 0
        while conflict is None and head < len(trail):
            false = -trail[head]
            head += 1
            watching = watches.get(false)
            if not watching:
                continue
            keep = 0
            for n, index in enumerate(watching):
                clause = clauses[index]
                if clause[0] == false:
                    clause[0], clause[1] = clause[1], false
                first = clause[0]
                if first in value:                      # already satisfied
                    watching[keep] = index
                    keep += 1
                    continue
                for k in range(2, len(clause)):
                    if -clause[k] not in value:         # watch this one instead
                        clause[1], clause[k] = clause[k], false
                        watches.setdefault(clause[1], []).append(index)
                        break
                else:
                    watching[keep] = index
                    keep += 1
                    if -first in value:
                        conflict = index
                        for rest in watching[n + 1:]:
                            watching[keep] = rest
                            keep += 1
                        break
                    value[first] = index
                    trail.append(first)
            del watching[keep:]

        if conflict is None:
            return None
        # walk back from the contradiction to the clauses it really used
        used = [conflict]
        needed = {abs(lit) for lit in clauses[conflict]}
        for lit in reversed(trail):
            reason = value[lit]
            if reason is not None and abs(lit) in needed:
                used.append(reason)
                needed.update(abs(other) for other in clauses[reason])
        return used


def check(clauses: list[list[int]], proof: list[list[int]]) -> None:
    """Raise :class:`ProofError` unless ``proof`` refutes ``clauses``."""
    database = _Database()
    for clause in clauses:
        database.add(clause)
    if not proof or proof[-1]:
        raise ProofError("the proof does not end in the empty clause")
    for number, clause in enumerate(proof):
        if database.refute([-lit for lit in clause]) is None:
            raise ProofError(f"step {number + 1} does not follow")
        database.add(clause)


def trim(clauses: list[list[int]], proof: list[list[int]]) -> list[list[int]]:
    """Check a proof and return only the steps the empty clause depends on."""
    database = _Database()
    for clause in clauses:
        database.add(clause)
    original = len(database.clauses)
    uses: list[list[int]] = []
    for number, clause in enumerate(proof):
        used = database.refute([-lit for lit in clause])
        if used is None:
            raise ProofError(f"step {number + 1} does not follow")
        uses.append(used)
        database.add(clause)
        if not clause:
            break
    else:
        raise ProofError("the proof does not end in the empty clause")
    needed = {len(uses) - 1}
    for step in range(len(uses) - 1, -1, -1):
        if step in needed:
            needed.update(index - original for index in uses[step] if index >= original)
    return [proof[step] for step in sorted(needed)]

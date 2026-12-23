"""A small SAT solver in pure Python: conflict-driven clause learning.

It is for places where ``python-sat`` cannot go, above all the web page, and
it offers only the part of that package's ``Solver`` that this library calls.
Clauses are lists of non-zero integers: ``3`` means variable 3 is true, ``-3``
that it is false.

The method is the usual one: watched literals, first-UIP learning, variable
activity, saved phases, Luby restarts and forgetting of weak learnt clauses.
There is no randomness, so the same clauses give the same run every time.

Inside, variable v is the literals ``2v`` (true) and ``2v + 1`` (false), so
``lit ^ 1`` is the opposite literal.
"""

from __future__ import annotations

from heapq import heapify, heappop, heappush

_RESTART = 32            # conflicts per unit of the Luby sequence
_GROWTH = 1.05           # how fast old conflicts fade from the activity scores
_KEEP = 4000             # learnt clauses before the first clear-out


def _luby(i: int) -> int:
    """Term i (from 0) of 1, 1, 2, 1, 1, 2, 4, ..."""
    size, power = 1, 0
    while size < i + 1:
        power += 1
        size = 2 * size + 1
    while size - 1 != i:
        size = (size - 1) // 2
        power -= 1
        i %= size
    return 1 << power


class Solver:
    def __init__(self, bootstrap_with=(), with_proof: bool = False):
        self._proof = [] if with_proof else None    # every clause learnt, in order
        self._ok = True
        self._n = 0
        self._value = [0, 0]        # per literal: 1 true, -1 false, 0 open
        self._watches = [[], []]    # per literal: long clauses to visit when it becomes true
        self._implies = [[], []]    # per literal: (literal it forces, binary clause)
        self._level = [0]           # per variable
        self._reason = [None]
        self._activity = [0.0]
        self._phase = [False]
        self._seen = [False]
        self._trail = []
        self._starts = []           # trail length at each decision
        self._head = 0              # trail entries already propagated
        self._heap = []             # (-activity, variable), with stale entries
        self._inc = 1.0
        self._learnt = []           # (number of levels, clause)
        self._max_learnt = _KEEP
        self._budget = None
        self._stats = {"restarts": 0, "conflicts": 0, "decisions": 0}
        for clause in bootstrap_with:
            self.add_clause(clause)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    # ---- the interface --------------------------------------------------
    def add_clause(self, clause) -> None:
        """Add a clause; allowed between calls to :meth:`solve`."""
        if not self._ok:
            return
        self._cancel(0)
        value = self._value
        lits = []
        for x in clause:
            if not x:
                raise ValueError("0 is not a literal")
            var = abs(x)
            if var > self._n:
                self._grow(var)
            lit = var << 1 | (x < 0)
            if value[lit] == 1 or lit ^ 1 in lits:
                return                      # already true, or x or not x
            if value[lit] == 0 and lit not in lits:
                lits.append(lit)
        if not lits:
            self._ok = False
        elif len(lits) == 1:
            self._assign(lits[0], None)
            if self._propagate() is not None:
                self._ok = False
        else:
            self._attach(lits)

    def solve(self) -> bool:
        """Whether the clauses can all be satisfied."""
        return self._search(None)

    def conf_budget(self, conflicts: int) -> None:
        """Limit :meth:`solve_limited` to this many conflicts per call."""
        self._budget = conflicts

    def solve_limited(self) -> bool | None:
        """Like :meth:`solve`, but None if the conflict budget runs out."""
        return self._search(self._budget)

    def get_model(self) -> list[int] | None:
        """The satisfying assignment found by the last successful solve."""
        if not self._ok:
            return None
        value = self._value
        return [v if value[v << 1] == 1 else -v for v in range(1, self._n + 1)]

    def accum_stats(self) -> dict:
        return dict(self._stats)

    def get_proof(self) -> list[str] | None:
        """With ``with_proof``, the clauses learnt, as DRUP lines: each follows
        by unit propagation from the clauses before it. Once nothing satisfies
        the clauses the last line is the empty one."""
        if self._proof is None:
            return None
        return self._proof + ([] if self._ok else ["0"])

    # ---- the machinery --------------------------------------------------
    def _grow(self, var: int) -> None:
        while self._n < var:
            self._n += 1
            self._value += (0, 0)
            self._watches += ([], [])
            self._implies += ([], [])
            self._level.append(0)
            self._reason.append(None)
            self._activity.append(0.0)
            self._phase.append(False)
            self._seen.append(False)
            heappush(self._heap, (0.0, self._n))

    def _attach(self, lits: list[int]) -> None:
        if len(lits) == 2:
            a, b = lits
            self._implies[a ^ 1].append((b, lits))
            self._implies[b ^ 1].append((a, lits))
        else:
            self._watches[lits[0] ^ 1].append(lits)
            self._watches[lits[1] ^ 1].append(lits)

    def _assign(self, lit: int, reason: list[int] | None) -> None:
        self._value[lit] = 1
        self._value[lit ^ 1] = -1
        self._level[lit >> 1] = len(self._starts)
        self._reason[lit >> 1] = reason
        self._trail.append(lit)

    def _rebuild_heap(self) -> None:
        value, activity = self._value, self._activity
        self._heap = [(-activity[v], v) for v in range(1, self._n + 1) if not value[v << 1]]
        heapify(self._heap)

    def _cancel(self, level: int) -> None:
        """Undo every decision above ``level``."""
        if len(self._starts) <= level:
            return
        start = self._starts[level]
        value, activity, heap, phase = self._value, self._activity, self._heap, self._phase
        for lit in self._trail[start:]:
            var = lit >> 1
            value[lit] = value[lit ^ 1] = 0
            phase[var] = not lit & 1
            heappush(heap, (-activity[var], var))
        del self._trail[start:]
        del self._starts[level:]
        self._head = start
        if len(heap) > 8 * self._n + 100:
            self._rebuild_heap()

    def _propagate(self) -> list[int] | None:
        """Follow every forced assignment; return a clause that cannot hold."""
        value, trail = self._value, self._trail
        watches, implies = self._watches, self._implies
        levels, reasons = self._level, self._reason
        depth = len(self._starts)
        head = self._head
        while head < len(trail):
            p = trail[head]
            head += 1
            for q, clause in implies[p]:
                v = value[q]
                if v == 1:
                    continue
                if v == -1:
                    self._head = head
                    return clause
                value[q] = 1
                value[q ^ 1] = -1
                levels[q >> 1] = depth
                reasons[q >> 1] = clause
                trail.append(q)
            watching = watches[p]
            if not watching:
                continue
            false = p ^ 1
            i = j = 0
            end = len(watching)
            while i < end:
                clause = watching[i]
                i += 1
                first = clause[0]
                if first == false:          # keep the false literal second
                    first = clause[0] = clause[1]
                    clause[1] = false
                if value[first] == 1:
                    watching[j] = clause
                    j += 1
                    continue
                for k in range(2, len(clause)):
                    other = clause[k]
                    if value[other] != -1:  # watch this one instead
                        clause[1] = other
                        clause[k] = false
                        watches[other ^ 1].append(clause)
                        break
                else:
                    watching[j] = clause
                    j += 1
                    if value[first] == -1:
                        del watching[j:i]
                        self._head = head
                        return clause
                    value[first] = 1
                    value[first ^ 1] = -1
                    levels[first >> 1] = depth
                    reasons[first >> 1] = clause
                    trail.append(first)
            del watching[j:]
        self._head = head
        return None

    def _bump(self, var: int) -> None:
        self._activity[var] += self._inc
        if self._activity[var] > 1e100:
            self._activity = [a * 1e-100 for a in self._activity]
            self._inc *= 1e-100
            self._rebuild_heap()

    def _analyze(self, conflict: list[int]) -> tuple[list[int], int]:
        """The clause to learn from a conflict, and the level to go back to."""
        seen, levels, reasons, trail = self._seen, self._level, self._reason, self._trail
        depth = len(self._starts)
        learnt = [0]
        marked = []
        pending = 0
        clause = conflict
        p = None
        index = len(trail) - 1
        while True:
            for q in clause:
                var = q >> 1
                if q != p and not seen[var] and levels[var] > 0:
                    seen[var] = True
                    marked.append(var)
                    self._bump(var)
                    if levels[var] >= depth:
                        pending += 1
                    else:
                        learnt.append(q)
            while not seen[trail[index] >> 1]:
                index -= 1
            p = trail[index]
            index -= 1
            clause = reasons[p >> 1]
            seen[p >> 1] = False
            pending -= 1
            if not pending:
                break
        learnt[0] = p ^ 1
        # Leave out literals that the rest of the clause already implies.
        kept = [learnt[0]]
        for q in learnt[1:]:
            why = reasons[q >> 1]
            if why is None or any(not seen[r >> 1] and levels[r >> 1] > 0
                                  for r in why if r >> 1 != q >> 1):
                kept.append(q)
        for var in marked:
            seen[var] = False
        back = 0
        if len(kept) > 1:
            latest = max(range(1, len(kept)), key=lambda k: levels[kept[k] >> 1])
            kept[1], kept[latest] = kept[latest], kept[1]
            back = levels[kept[1] >> 1]
        return kept, back

    def _forget(self) -> None:
        """Drop the half of the learnt clauses that span the most levels."""
        locked = {id(self._reason[lit >> 1]) for lit in self._trail}
        self._learnt.sort(key=lambda entry: entry[0])
        drop = {id(c) for _, c in self._learnt[len(self._learnt) // 2:] if id(c) not in locked}
        self._learnt = [entry for entry in self._learnt if id(entry[1]) not in drop]
        for watching in self._watches:
            watching[:] = [c for c in watching if id(c) not in drop]
        self._max_learnt += 500

    def _search(self, budget: int | None) -> bool | None:
        if not self._ok:
            return False
        self._cancel(0)
        if self._propagate() is not None:
            self._ok = False
            return False
        stats = self._stats
        restarts, until_restart = 0, _RESTART
        spent = 0
        while True:
            conflict = self._propagate()
            if conflict is not None:
                stats["conflicts"] += 1
                spent += 1
                if not self._starts:
                    self._ok = False
                    return False
                learnt, back = self._analyze(conflict)
                if self._proof is not None:
                    self._proof.append(" ".join(
                        [str(-(lit >> 1) if lit & 1 else lit >> 1) for lit in learnt] + ["0"]))
                self._cancel(back)
                if len(learnt) == 1:
                    self._assign(learnt[0], None)
                else:
                    span = len({self._level[q >> 1] for q in learnt[1:]})
                    self._attach(learnt)
                    if len(learnt) > 2:
                        self._learnt.append((span, learnt))
                    self._assign(learnt[0], learnt)
                self._inc *= _GROWTH
                until_restart -= 1
                if budget is not None and spent >= budget:
                    self._cancel(0)
                    return None
                continue
            if until_restart <= 0:
                restarts += 1
                stats["restarts"] += 1
                until_restart = _RESTART * _luby(restarts)
                self._cancel(0)
                if len(self._learnt) > self._max_learnt:
                    self._forget()
                continue
            value, heap = self._value, self._heap
            while heap:
                var = heappop(heap)[1]
                if not value[var << 1]:
                    break
            else:
                return True
            stats["decisions"] += 1
            self._starts.append(len(self._trail))
            self._assign(var << 1 | (not self._phase[var]), None)

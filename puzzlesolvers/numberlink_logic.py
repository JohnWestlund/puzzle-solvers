"""Numberlink as a deduction problem (see :mod:`puzzlesolvers.deduce`).

One variable per edge between neighbouring open cells, in the order of
``Numberlink.edges()``: true means a path uses it. Counting rules give each
endpoint one edge and every other cell two (or none, without ``fill``). The
rules below add what counting cannot see, each of them something a player
does:

* never close a loop, never join two different letters
* every letter's two halves must still be able to reach each other
* every stretch of path must still be able to reach some letter
* (fill) in each area, black and white squares must still pair off
"""

from __future__ import annotations

from .deduce import Model, Rules


class _PathRules(Rules):
    def __init__(self, puzzle, edges):
        w, n = puzzle.width, puzzle.width * puzzle.height
        self.fill = puzzle.fill
        self.edges = edges
        self.at = [[] for _ in range(n)]
        for v, (i, j) in enumerate(edges, 1):
            self.at[i].append(v)
            self.at[j].append(v)
        walls = {y * w + x for x, y in puzzle.walls}
        self.cells = [i for i in range(n) if i not in walls]
        self.colour = [1 - 2 * ((i % w + i // w) % 2) for i in range(n)]
        self.ends = [tuple(y * w + x for x, y in puzzle.pairs[label]) for label in puzzle.pairs]
        self.is_end = [False] * n
        # fragments: cells already joined by used edges (union-find with undo)
        self.parent = list(range(n))
        self.label: list = [None] * n           # by fragment root
        self.members = [[i] for i in range(n)]  # by fragment root
        self.used = [0] * n                     # used edges at each cell
        self.history: list = []
        for k, pair in enumerate(self.ends):
            for c in pair:
                self.label[c] = k
                self.is_end[c] = True

    def _find(self, c: int) -> int:
        parent = self.parent
        while parent[c] != c:
            c = parent[c]
        return c

    def assigned_true(self, var, values):
        i, j = self.edges[var - 1]
        a, b = self._find(i), self._find(j)
        if a == b:
            return None                                  # a loop
        label, members = self.label, self.members
        if label[a] is not None and label[b] is not None and label[a] != label[b]:
            return None                                  # two letters joined
        if len(members[a]) < len(members[b]):
            a, b = b, a
        self.history.append((i, j, a, b, label[a], len(members[a])))
        gained = label[a] is None and label[b] is not None
        rescan = members[b] + members[a] if gained else members[b]
        self.parent[b] = a
        if gained:
            label[a] = label[b]
        members[a].extend(members[b])
        self.used[i] += 1
        self.used[j] += 1

        implied = []
        find, edges = self._find, self.edges
        for c in rescan:
            for e in self.at[c]:
                if not values[e]:
                    p, q = edges[e - 1]
                    p, q = find(p), find(q)
                    if p == q or (label[p] is not None and label[q] is not None
                                  and label[p] != label[q]):
                        implied.append(-e)
        return implied

    def mark(self):
        return len(self.history)

    def undo(self, mark):
        history = self.history
        while len(history) > mark:
            i, j, a, b, old_label, old_size = history.pop()
            self.parent[b] = b
            self.label[a] = old_label
            del self.members[a][old_size:]
            self.used[i] -= 1
            self.used[j] -= 1

    def consistent(self, values) -> bool:
        parent = self.parent
        root = [0] * len(parent)
        for c in self.cells:
            r = c
            while parent[r] != r:
                r = parent[r]
            root[c] = r
        # group fragments that unused edges could still connect
        area = list(range(len(parent)))

        def find(x: int) -> int:
            while area[x] != x:
                area[x] = x = area[area[x]]
            return x

        for v, (i, j) in enumerate(self.edges, 1):
            if not values[v]:
                p, q = find(root[i]), find(root[j])
                if p != q:
                    area[p] = q
        for a, b in self.ends:                  # the two halves can still meet
            if root[a] != root[b] and find(root[a]) != find(root[b]):
                return False

        has_letter = set()                      # areas with an unfinished letter
        for a, b in self.ends:
            if root[a] != root[b]:
                has_letter.add(find(root[a]))
        excess: dict[int, int] = {}
        label, used, fill = self.label, self.used, self.fill
        for c in self.cells:
            want = 1 if self.is_end[c] else 2
            rest = want - used[c]
            if not rest or (not fill and not used[c] and not self.is_end[c]):
                continue
            where = find(root[c])
            if label[root[c]] is None and where not in has_letter:
                return False                    # a piece of path no letter can reach
            if fill:
                excess[where] = excess.get(where, 0) + rest * self.colour[c]
        return not any(excess.values())


def model(puzzle) -> Model:
    edges = puzzle.edges()
    at: dict[int, list[int]] = {}
    for v, (i, j) in enumerate(edges, 1):
        at.setdefault(i, []).append(v)
        at.setdefault(j, []).append(v)
    w = puzzle.width
    ends = {y * w + x for pair in puzzle.pairs.values() for x, y in pair}
    walls = {y * w + x for x, y in puzzle.walls}
    groups = []
    for c in range(w * puzzle.height):
        if c in walls:
            continue
        allowed = (1,) if c in ends else ((2,) if puzzle.fill else (0, 2))
        groups.append((at.get(c, []), allowed))
    return Model(len(edges), groups, _PathRules(puzzle, edges))

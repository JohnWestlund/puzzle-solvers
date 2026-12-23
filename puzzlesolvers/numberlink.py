"""Numberlink / Flow: join each pair of matching endpoints with a path.

This replaces ``connections.py`` and ``grid.py``. Rules: paths run between
orthogonal neighbours, never cross or share a cell, never enter walls, and
with ``fill=True`` (the Flow rule, the default) every open cell is used.

The solver grows one path at a time from its head and prunes with checks that
are exact consequences of the rules, so it never discards a real solution:

* reachability: every unfinished head can still reach its target
* stranded regions (fill): every empty region is reachable by some unfinished
  pair from both its head and its target
* dead ends (fill): every empty cell has at least two neighbours a path could
  arrive from or leave to

It branches on the head with the fewest moves; a head with one move is forced,
which is how a human solves most of a good puzzle. Solutions are dicts of
label -> list of (x, y) cells from the first endpoint to the second.

Two backends give the same answers: the search described above (standard
library only) and a SAT model (:mod:`puzzlesolvers.numberlink_sat`, needs the
optional python-sat package), which is far faster on large grids. Pass
``backend="search"`` or ``backend="sat"`` to choose. The default, ``"auto"``,
takes SAT when python-sat is installed, except when the caller passes
``stats``: those are the search's counters, which ratings are built on.
"""

from __future__ import annotations

import random
from typing import Iterable, Iterator, Mapping

from . import deduce, gridfmt, numberlink_logic, numberlink_sat
from .core import Rating, SearchBudgetExceeded, SearchStats, is_cell

Cell = tuple[int, int]
EMPTY, WALL = -1, -2
BACKENDS = ("auto", "search", "sat", "builtin")


class Numberlink:
    def __init__(self, width: int, height: int,
                 pairs: Mapping[str, tuple[Cell, Cell]],
                 walls: Iterable[Cell] = (), fill: bool = True):
        self.width, self.height = width, height
        self.walls = frozenset(walls)
        self.pairs = {str(k): (tuple(a), tuple(b)) for k, (a, b) in pairs.items()}
        self.fill = fill
        seen: set = set()
        for label, ends in self.pairs.items():
            if gridfmt._INT.match(label):
                raise ValueError(f"label {label!r} looks like a number")
            for c in ends:
                if not (0 <= c[0] < width and 0 <= c[1] < height):
                    raise ValueError(f"endpoint {c} of {label!r} is off the grid")
                if c in self.walls:
                    raise ValueError(f"endpoint {c} of {label!r} is a wall")
                if c in seen:
                    raise ValueError(f"two endpoints share cell {c}")
                seen.add(c)

    # ---- text -----------------------------------------------------------
    @classmethod
    def from_text(cls, text: str, fill: bool = True) -> "Numberlink":
        rows = gridfmt.parse(text)
        ends: dict[str, list] = {}
        walls = set()
        for y, row in enumerate(rows):
            for x, cell in enumerate(row):
                if cell is gridfmt.WALL:
                    walls.add((x, y))
                elif cell is not gridfmt.OPEN:
                    ends.setdefault(cell, []).append((x, y))
        for label, cells in ends.items():
            if len(cells) != 2:
                raise ValueError(f"label {label!r} needs exactly two endpoints, has {len(cells)}")
        return cls(len(rows[0]), len(rows), {k: (v[0], v[1]) for k, v in ends.items()},
                   walls, fill)

    def to_text(self) -> str:
        rows = [[gridfmt.WALL if (x, y) in self.walls else gridfmt.OPEN
                 for x in range(self.width)] for y in range(self.height)]
        for label, (a, b) in self.pairs.items():
            rows[a[1]][a[0]] = label
            rows[b[1]][b[0]] = label
        return gridfmt.format(rows)

    @property
    def open_cells(self) -> int:
        return self.width * self.height - len(self.walls)

    def edges(self) -> list[tuple[int, int]]:
        """Pairs of neighbouring cells a path could step between, in order.

        Cells are numbered ``y * width + x``. Cells come in order, each with its
        right and then its lower neighbour. Walls are left out, and so are two
        endpoints with different labels. The SAT model and the deduction model
        (and so the proofs in level packs) number their variables this way.
        """
        w, h = self.width, self.height
        walls = {y * w + x for x, y in self.walls}
        end = {y * w + x: label for label, ends in self.pairs.items() for x, y in ends}
        out = []
        for i in range(w * h):
            if i in walls:
                continue
            for j, inside in ((i + 1, i % w < w - 1), (i + w, i < w * (h - 1))):
                if inside and j not in walls and not (
                        i in end and j in end and end[i] != end[j]):
                    out.append((i, j))
        return out

    # ---- solving --------------------------------------------------------
    def parity_ok(self) -> bool:
        """False if counting checkerboard squares proves there is no solution.

        Colour the grid like a chessboard, black +1 and white -1. A path
        alternates colours, so its cells add up to +1 or -1 when both ends have
        that colour and to 0 otherwise. With ``fill``, each connected area of
        open cells must therefore add up to what its pairs add up to. Some
        unsolvable puzzles that fail this take either backend a very long time
        to refute by search.
        """
        if not self.fill:
            return True
        colour = {(x, y): 1 - 2 * ((x + y) % 2)
                  for y in range(self.height) for x in range(self.width)
                  if (x, y) not in self.walls}
        area: dict[Cell, int] = {}
        excess: list[int] = []                  # cells minus pairs, per area
        for start in colour:
            if start in area:
                continue
            area[start] = len(excess)
            stack, total = [start], 0
            while stack:
                x, y = cell = stack.pop()
                total += colour[cell]
                for nb in ((x + 1, y), (x, y + 1), (x - 1, y), (x, y - 1)):
                    if nb in colour and nb not in area:
                        area[nb] = area[start]
                        stack.append(nb)
            excess.append(total)
        for a, b in self.pairs.values():
            if area[a] != area[b]:
                return False
            excess[area[a]] -= (colour[a] + colour[b]) // 2
        return not any(excess)

    def rim_crossing(self) -> tuple[str, str] | None:
        """Two pairs whose ends take turns around the edge of the grid, or None.

        Two paths inside a rectangle that join alternating points of its edge
        have to cross, so such a puzzle has no solution, filled or not, however
        its walls lie. Search can take a very long time to find that out: two
        pairs at opposite corners of an empty 10x10 are enough.
        """
        right, bottom = self.width - 1, self.height - 1

        def place(cell: Cell) -> int | None:    # distance round the edge
            x, y = cell
            if y == 0:
                return x
            if x == right:
                return right + y
            if y == bottom:
                return right + bottom + (right - x)
            if x == 0:
                return 2 * right + bottom + (bottom - y)
            return None

        seen: list[tuple[str, int, int]] = []
        for label, ends in self.pairs.items():
            places = [place(end) for end in ends]
            if None in places:
                continue
            low, high = sorted(places)
            for other, a, b in seen:
                if (low < a < high) != (low < b < high):
                    return other, label
            seen.append((label, low, high))
        return None

    def cut_off(self) -> str | None:
        """A label whose two ends walls separate, or None."""
        for label, (start, goal) in self.pairs.items():
            seen, stack = {start}, [start]
            while stack:
                x, y = stack.pop()
                for nx, ny in ((x + 1, y), (x, y + 1), (x - 1, y), (x, y - 1)):
                    if (0 <= nx < self.width and 0 <= ny < self.height
                            and (nx, ny) not in self.walls and (nx, ny) not in seen):
                        seen.add((nx, ny))
                        stack.append((nx, ny))
            if goal not in seen:
                return label
        return None

    def why_unsolvable(self) -> str:
        """Why there is no solution, in words, when a check that needs no search
        proves it; "" when none does (which is not to say there is one)."""
        cut = self.cut_off()
        if cut:
            return f"Walls cut the two {cut} squares off from each other."
        crossing = self.rim_crossing()
        if crossing:
            a, b = crossing
            return (f"Going round the edge of the grid you meet {a}, {b}, {a}, {b}, "
                    f"so the {a} path and the {b} path would have to cross.")
        if not self.parity_ok():
            return ("Colour the squares like a chessboard: the paths could never use the "
                    "right number of black and white squares"
                    + (" in every walled-off area." if self.walls else "."))
        return ""

    def solutions(self, limit: int | None = None,
                  stats: SearchStats | None = None,
                  backend: str = "auto") -> Iterator[dict[str, list[Cell]]]:
        """Yield distinct solutions (distinct paths), at most ``limit``."""
        if backend not in BACKENDS:
            raise ValueError(f"backend must be one of {BACKENDS}, not {backend!r}")
        if limit is not None and limit <= 0:
            return iter(())
        if backend == "auto":
            use_sat = stats is None and numberlink_sat.available()
            backend = "sat" if use_sat else "search"
        if backend == "sat":
            return numberlink_sat.solutions(self, limit, stats)
        if backend == "builtin":
            return numberlink_sat.solutions(self, limit, stats, engine="builtin")
        return self._search(limit, stats)

    def _search(self, limit: int | None,
                stats: SearchStats | None) -> Iterator[dict[str, list[Cell]]]:
        stats = stats if stats is not None else SearchStats()
        if not self.parity_ok() or self.rim_crossing():
            stats.visit(0)
            return
        w, h = self.width, self.height
        n = w * h
        nbrs = []
        for i in range(n):
            x, y = i % w, i // w
            nbrs.append([j for j, ok in ((i - w, y > 0), (i + w, y < h - 1),
                                         (i - 1, x > 0), (i + 1, x < w - 1)) if ok])
        owner = [EMPTY] * n
        for x, y in self.walls:
            owner[y * w + x] = WALL
        labels = list(self.pairs)
        K = len(labels)
        ends = []          # ends[k] = [tip grown from endpoint a, tip grown from b]
        halves = []        # halves[k] = [cells from a, cells from b]
        for k, label in enumerate(labels):
            (ax, ay), (bx, by) = self.pairs[label]
            a, b = ay * w + ax, by * w + bx
            owner[a] = owner[b] = k
            ends.append([a, b])
            halves.append([[a], [b]])
        active = set(range(K))
        empty = [sum(1 for v in owner if v == EMPTY)]
        fill = self.fill
        found = [0]

        def feasible() -> bool:
            comp = [-1] * n
            ncomp = 0
            for s in range(n):
                if owner[s] == EMPTY and comp[s] < 0:
                    comp[s] = ncomp
                    stack = [s]
                    while stack:
                        c = stack.pop()
                        for d in nbrs[c]:
                            if owner[d] == EMPTY and comp[d] < 0:
                                comp[d] = ncomp
                                stack.append(d)
                    ncomp += 1
            # A pair's remaining path lies inside ONE empty region (or none, if
            # its tips touch), so it can serve at most one region.
            options: dict[int, list[int]] = {}
            for k in active:
                p, q = ends[k]
                touching = q in nbrs[p]
                both = ({comp[d] for d in nbrs[p] if owner[d] == EMPTY}
                        & {comp[d] for d in nbrs[q] if owner[d] == EMPTY})
                if not both and not touching:
                    return False
                options[k] = sorted(both)
            if not fill:
                return True
            if ncomp > len(active):
                return False
            # Every region needs its own pair: a bipartite matching (Hall).
            match: dict[int, int] = {}          # pair -> region
            by_region: dict[int, list[int]] = {}
            for k, regions in options.items():
                for r in regions:
                    by_region.setdefault(r, []).append(k)
            owner_of: dict[int, int] = {}       # region -> pair

            def augment(r: int, seen: set) -> bool:
                for k in by_region.get(r, ()):
                    if k in seen:
                        continue
                    seen.add(k)
                    if k not in match or augment(match[k], seen):
                        match[k] = r
                        owner_of[r] = k
                        return True
                return False

            for r in range(ncomp):
                if not augment(r, set()):
                    return False              # an empty region nobody can fill
            tips = set()
            for k in active:
                tips.update(ends[k])
            for c in range(n):
                if owner[c] == EMPTY:
                    exits = 0
                    for d in nbrs[c]:
                        if owner[d] == EMPTY or d in tips:
                            exits += 1
                    if exits < 2:
                        return False          # a dead-end cell
            return True

        def finish() -> dict[str, list[Cell]]:
            out = {}
            for k in range(K):
                cells = halves[k][0] + halves[k][1][::-1]
                out[labels[k]] = [(i % w, i // w) for i in cells]
            return out

        JOIN = -1

        def search(depth: int) -> Iterator[dict]:
            stats.visit(depth)
            if not active:
                if not fill or empty[0] == 0:
                    found[0] += 1
                    stats.solutions += 1
                    yield finish()
                return
            if not feasible():
                return
            best = None
            for k in sorted(active):
                p, q = ends[k]
                touching = q in nbrs[p]
                for side, tip in ((0, p), (1, q)):
                    moves = [JOIN] if touching else []
                    moves += [d for d in nbrs[tip] if owner[d] == EMPTY]
                    if not moves:
                        return
                    if best is None or len(moves) < len(best[2]):
                        best = (k, side, moves)
                if len(best[2]) == 1:
                    break
            k, side, moves = best
            if len(moves) > 1:
                # Hug walls and other paths first: it finds answers sooner.
                moves.sort(key=lambda d: -1 if d == JOIN else
                           sum(1 for e in nbrs[d] if owner[e] == EMPTY))
            branching = len(moves) > 1
            if branching:
                stats.guesses += 1
            nd = depth + 1 if branching else depth
            for d in moves:
                if d == JOIN:
                    active.discard(k)
                    yield from search(nd)
                    active.add(k)
                else:
                    prev = ends[k][side]
                    owner[d] = k
                    ends[k][side] = d
                    halves[k][side].append(d)
                    empty[0] -= 1
                    yield from search(nd)
                    empty[0] += 1
                    halves[k][side].pop()
                    ends[k][side] = prev
                    owner[d] = EMPTY
                if limit is not None and found[0] >= limit:
                    return

        yield from search(0)

    def solve(self, backend: str = "auto"):
        return next(self.solutions(limit=1, backend=backend), None)

    def count(self, limit: int | None = 2, backend: str = "auto") -> int:
        return sum(1 for _ in self.solutions(limit, backend=backend))

    def rate(self) -> Rating:
        """Difficulty, always measured on the search backend."""
        stats = SearchStats()
        for _ in self.solutions(limit=2, stats=stats, backend="search"):
            pass
        return Rating.from_stats(stats, size=self.open_cells)

    # ---- deduction and proofs --------------------------------------------
    def logic_model(self) -> deduce.Model:
        return numberlink_logic.model(self)

    def deduce(self, limit: int = 2, max_trials: int | None = None) -> deduce.Result:
        """Solve by propagation and look-ahead; ``result.tree`` is the proof."""
        return deduce.solve(self.logic_model(), limit, max_trials)

    def paths(self, true_vars: Iterable[int]) -> dict[str, list[Cell]]:
        """The paths formed by the used edges (numbered as in :meth:`edges`)."""
        edges = self.edges()
        nbrs: dict[int, list[int]] = {}
        for v in true_vars:
            i, j = edges[v - 1]
            nbrs.setdefault(i, []).append(j)
            nbrs.setdefault(j, []).append(i)
        w = self.width
        out = {}
        for label, ((x, y), _) in self.pairs.items():
            path, prev, cur = [(x, y)], None, y * w + x
            while True:
                onward = [n for n in nbrs.get(cur, ()) if n != prev]
                if not onward or len(path) > w * self.height:
                    break
                prev, cur = cur, onward[0]
                path.append((cur % w, cur // w))
            out[label] = path
        return out

    def check_proof(self, solution: Mapping[str, list[Cell]], proof: dict) -> list[str]:
        """Problems with a claim that ``solution`` is the only one ([] if none)."""
        problems = self.check(solution)
        try:
            found = deduce.check(self.logic_model(), proof)
        except deduce.ProofError as error:
            return problems + [f"proof: {error}"]
        if len(found) != 1:
            return problems + [f"proof arrives at {len(found)} solutions, not one"]
        proved = self.paths(found[0])
        if _step_sets(proved) != _step_sets(solution):
            problems.append("proof arrives at a different solution")
        return problems

    def is_unique(self) -> bool:
        """Exactly one solution? With python-sat, or the much slower built-in
        SAT solver without it; the answer is the same."""
        backend = "sat" if numberlink_sat.available() else "builtin"
        return self.count(2, backend=backend) == 1

    def check(self, solution: Mapping[str, list[Cell]]) -> list[str]:
        """Problems with a proposed solution ([] means it is valid)."""
        if not isinstance(solution, Mapping):
            return ["the solution is not a mapping from labels to paths"]
        problems = []
        used: dict[Cell, str] = {}
        for label, (a, b) in self.pairs.items():
            path = solution.get(label, [])
            if not isinstance(path, (tuple, list)) or not all(map(is_cell, path)):
                problems.append(f"{label}: path is not a list of (x, y) cells")
                continue
            path = [tuple(c) for c in path]
            if not path:
                problems.append(f"{label}: no path")
                continue
            if {path[0], path[-1]} != {a, b}:
                problems.append(f"{label}: path does not join its endpoints")
            for p, q in zip(path, path[1:]):
                if abs(p[0] - q[0]) + abs(p[1] - q[1]) != 1:
                    problems.append(f"{label}: step {p}->{q} is not to a neighbour")
            for c in path:
                if not (0 <= c[0] < self.width and 0 <= c[1] < self.height):
                    problems.append(f"{label}: {c} is off the grid")
                elif c in self.walls:
                    problems.append(f"{label}: {c} is a wall")
                if c in used:
                    problems.append(f"{label}: {c} already used by {used[c]}")
                used[c] = label
        extra = set(solution) - set(self.pairs)
        if extra:
            problems.append(f"unknown labels {sorted(extra)}")
        if self.fill and len(used) != self.open_cells:
            problems.append(f"{self.open_cells - len(used)} open cells unused")
        return problems

    def render(self, solution=None, color: bool = False) -> str:
        """Endpoints in upper case, path cells in lower case, walls as #."""
        grid = [["#" if (x, y) in self.walls else "." for x in range(self.width)]
                for y in range(self.height)]
        index = {label: k for k, label in enumerate(self.pairs)}
        for label, path in (solution or {}).items():
            for x, y in path:
                grid[y][x] = _paint(label[0].lower(), index[label], color)
        for label, (a, b) in self.pairs.items():
            for x, y in (a, b):
                grid[y][x] = _paint(label[0].upper(), index[label], color)
        return "\n".join(" ".join(r) for r in grid)


def _step_sets(solution) -> dict:
    """Each path as its set of steps, so that direction does not matter."""
    return {label: {frozenset((tuple(a), tuple(b))) for a, b in zip(path, path[1:])}
            for label, path in solution.items()}


_COLORS = ["\033[91m", "\033[92m", "\033[93m", "\033[94m", "\033[95m", "\033[96m",
           "\033[31m", "\033[32m", "\033[33m", "\033[34m", "\033[35m", "\033[36m"]


def _paint(ch: str, k: int, color: bool) -> str:
    return f"{_COLORS[k % len(_COLORS)]}{ch}\033[0m" if color else ch


def _touches(p: list[Cell], q: list[Cell], end: Cell, nb: Cell) -> bool:
    """Would joining p (at ``end``) to q (at ``nb``) make the path touch itself?"""
    small, big = (p, set(q)) if len(p) <= len(q) else (q, set(p))
    for x, y in small:
        for c in ((x + 1, y), (x, y + 1), (x - 1, y), (x, y - 1)):
            if c in big and {c, (x, y)} != {end, nb}:
                return True
    return False


def random_cover(rng: random.Random, width: int, height: int, n_paths: int,
                 walls: Iterable[Cell] = (), min_len: int = 3,
                 max_tries: int = 500, slack: int = 0) -> list[list[Cell]] | None:
    """A random partition of the open cells into ``n_paths`` simple paths.

    Starts with every cell as its own path and joins adjacent path ends at
    random until ``n_paths`` remain (or up to ``n_paths + slack`` when no
    join is left). A join is skipped if the merged path
    would run alongside itself: such a path can be rerouted inside its own
    cells, so the puzzle could never have a unique answer.
    """
    walls = set(walls)
    cells = [(x, y) for y in range(height) for x in range(width) if (x, y) not in walls]
    for _ in range(max_tries):
        paths = {i: [c] for i, c in enumerate(cells)}
        where = {c: i for i, c in enumerate(cells)}
        while len(paths) > n_paths:
            joins = []
            for i, p in paths.items():
                for end in {p[0], p[-1]}:
                    x, y = end
                    for nb in ((x + 1, y), (x, y + 1), (x - 1, y), (x, y - 1)):
                        j = where.get(nb)
                        if j is not None and j != i:
                            q = paths[j]
                            if (nb == q[0] or nb == q[-1]) and not _touches(p, q, end, nb):
                                joins.append((end, nb))
            if not joins:
                break
            # Prefer joins involving short paths so lengths even out.
            joins.sort(key=lambda e: len(paths[where[e[0]]]) + len(paths[where[e[1]]]))
            end, nb = rng.choice(joins[:max(1, len(joins) // 3)])
            i, j = where[end], where[nb]
            p, q = paths.pop(i), paths.pop(j)
            if p[-1] != end:
                p.reverse()
            if q[0] != nb:
                q.reverse()
            merged = p + q
            paths[i] = merged
            for c in merged:
                where[c] = i
        result = list(paths.values())
        if n_paths <= len(result) <= n_paths + slack and all(len(p) >= min_len for p in result):
            return result
    return None


def mixed_cover(rng: random.Random, width: int, height: int, n_paths: int,
                walls: Iterable[Cell] = (), min_len: int = 3, slack: int = 2,
                max_steps: int | None = None) -> list[list[Cell]] | None:
    """A random partition of the open cells into paths, for large grids.

    Like :func:`random_cover` it returns paths that never run alongside
    themselves, between ``n_paths`` and ``n_paths + slack`` of them, but it
    does not get stuck: besides joining two path ends it can reconnect an end
    to the middle of a neighbouring path, which hands part of that path over
    and mixes the shapes until everything fits.
    """
    walls = set(walls)
    nbrs = {}
    for y in range(height):
        for x in range(width):
            if (x, y) not in walls:
                nbrs[x, y] = [c for c in ((x + 1, y), (x, y + 1), (x - 1, y), (x, y - 1))
                              if 0 <= c[0] < width and 0 <= c[1] < height and c not in walls]
    paths = {i: [c] for i, c in enumerate(nbrs)}
    where = {c: i for i, c in enumerate(nbrs)}

    def induced(path: list) -> bool:
        place = {c: k for k, c in enumerate(path)}
        return all(abs(place[d] - k) == 1
                   for k, c in enumerate(path) for d in nbrs[c] if d in place)

    def put(i: int, path: list) -> None:
        paths[i] = path
        for c in path:
            where[c] = i

    for _ in range(max_steps or 300 * len(nbrs)):
        if (n_paths <= len(paths) <= n_paths + slack
                and all(len(p) >= min_len for p in paths.values())):
            return list(paths.values())
        ids = list(paths)
        i, other = rng.choice(ids), rng.choice(ids)
        if len(paths[other]) < len(paths[i]):
            i = other                                   # favour short paths
        path = paths[i][::-1] if rng.random() < 0.5 else paths[i]
        end = path[-1]
        choices = [c for c in nbrs[end] if where[c] != i]
        if not choices:
            continue
        cell = rng.choice(choices)
        j = where[cell]
        theirs = paths[j]
        k = theirs.index(cell)
        if k in (0, len(theirs) - 1):                   # end meets end: join
            joined = path + (theirs if k == 0 else theirs[::-1])
            if len(paths) > n_paths and induced(joined):
                del paths[j]
                put(i, joined)
        else:                                           # take one side of theirs
            halves = [(theirs[k:], theirs[:k]), (theirs[k::-1], theirs[k + 1:])]
            rng.shuffle(halves)
            for take, leave in halves:
                if induced(path + take):
                    put(i, path + take)
                    put(j, leave)
                    break
    return None


#: Above this many open cells :func:`generate` switches to the large-grid method.
LARGE = 81
#: Path covers that may fail in a row before the request is called impossible.
GIVE_UP = 10


def _check_request(width: int, height: int, n_pairs: int, walls: set, min_len: int) -> None:
    """Refuse at once what no amount of trying could produce."""
    if width < 1 or height < 1:
        raise ValueError("the grid needs a width and a height of at least 1")
    if n_pairs < 1:
        raise ValueError("need at least one pair")
    open_cells = {(x, y) for y in range(height) for x in range(width)} - walls
    if n_pairs * max(min_len, 2) > len(open_cells):
        raise ValueError(f"{n_pairs} pairs need {n_pairs * max(min_len, 2)} open cells, "
                         f"there are {len(open_cells)}")
    while open_cells:                   # every walled-off area needs room for a path
        area = [open_cells.pop()]
        for x, y in area:
            for nb in ((x + 1, y), (x, y + 1), (x - 1, y), (x, y - 1)):
                if nb in open_cells:
                    open_cells.remove(nb)
                    area.append(nb)
        if len(area) < max(min_len, 2):
            raise ValueError(f"the walls cut off an area of {len(area)} cells, too small "
                             "for a path")


def generate(rng: random.Random, width: int, height: int, n_pairs: int,
             walls: Iterable[Cell] = (), unique: bool = True, min_len: int = 3,
             max_tries: int = 500, max_nodes: int | None = 5_000,
             slack: int = 2) -> Numberlink:
    """A random Flow puzzle built from a random path cover.

    With ``unique=True`` (the default) only puzzles with exactly one solution
    are returned. Candidates whose uniqueness check needs more than
    ``max_nodes`` search states are skipped (unique puzzles usually need a
    few hundred). The puzzle has between ``n_pairs`` and ``n_pairs + slack``
    pairs: larger grids often cannot be joined down further. Flow-style grids are usually
    unique with roughly one pair per side cell (7 pairs on 7x7, 9 on 9x9).

    Grids with more than :data:`LARGE` open cells use :func:`mixed_cover` and
    an exact uniqueness test with no search budget (``max_nodes`` is not
    used). A seed gives the same puzzle with or without python-sat; without it
    12x12 takes seconds and 14x14 can take over a minute.
    """
    walls = set(walls)
    cells = width * height - len(walls)
    _check_request(width, height, n_pairs, walls, min_len)
    if cells > LARGE:
        failed = 0
        for _ in range(max_tries):
            cover = mixed_cover(rng, width, height, n_pairs, walls, min_len, slack)
            if cover is None:
                failed += 1
                if failed >= GIVE_UP:
                    raise RuntimeError(f"cannot cut this grid into {n_pairs} paths of at "
                                       f"least {min_len} cells; ask for fewer pairs")
                continue
            failed = 0
            puzzle = Numberlink(width, height,
                                {_label(k): (p[0], p[-1]) for k, p in enumerate(cover)}, walls)
            if not unique or puzzle.is_unique():
                return puzzle
        raise RuntimeError("no puzzle found; loosen the constraints or raise max_tries")
    for _ in range(max_tries):
        cover = random_cover(rng, width, height, n_pairs, walls, min_len,
                             max_tries=20, slack=slack)
        if cover is None:
            continue
        pairs = {_label(k): (p[0], p[-1]) for k, p in enumerate(cover)}
        puzzle = Numberlink(width, height, pairs, walls)
        if unique:
            try:
                # The search backend, so a seed gives the same puzzle with
                # or without python-sat installed.
                n = sum(1 for _ in puzzle.solutions(2, SearchStats(max_nodes=max_nodes),
                                                    backend="search"))
            except SearchBudgetExceeded:
                continue
            if n != 1:
                continue
        return puzzle
    raise RuntimeError("no puzzle found; loosen the constraints or raise max_tries")


def _label(k: int) -> str:
    import string
    return string.ascii_uppercase[k] if k < 26 else f"P{k}"

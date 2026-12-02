"""Fast solver: commit to exits one at a time.

Idea
    Letting a block leave never makes a solvable position unsolvable: slides can
    be undone, and a missing block only frees space (and counts towards ice). So
    instead of searching for the whole solution at once, repeat:

        1. search for a short way to make *one more* block leave,
        2. commit to it,
        3. start again from the new position.

    Each search is shallow, so it explores far fewer states than a search over
    the whole level. The answer is not always the shortest, but this solver
    never gets stuck: if a search runs dry, no block can ever leave again and
    the level really is unsolvable.
"""
from __future__ import annotations

import heapq
import time

from engine import INF, Compiled
from level import Level
from rules import DEFAULT, Options
from solvers.common import SOLVED, TIMEOUT, UNSOLVABLE, SolveResult

WEIGHT = 2.0     # how strongly the total-distance estimate steers a phase (1 = plain A*)
MAX_STATES = 3_000_000   # give up (as TIMEOUT) rather than exhaust memory


class _Timeout(Exception):
    pass


def _next_exit(C: Compiled, state, exited, base, first, deadline, stats):
    """Short slide sequence after which exited > base (or the level is won).

    Returns (state, exited, [moves]) or None if no block can ever leave.
    """
    h0 = C.heuristic(state)
    nodes = {state: (0, exited, h0, None, None)}     # state -> g, exited, h, parent, move
    counter = 0
    heap = [(WEIGHT * h0, 0, counter, state)]
    while heap:
        _, _, _, s = heapq.heappop(heap)
        g, e, h, _, _ = nodes[s]
        if g and (e > base or C.is_goal(s)):
            reached, reached_exited = s, e
            path = []
            while s is not None:
                _, _, _, parent, mv = nodes[s]
                if mv is not None:
                    path.append(mv)
                s = parent
            path.reverse()
            return reached, reached_exited, path
        stats["expanded"] += 1
        if len(nodes) > stats.get("peak_states", 0):
            stats["peak_states"] = len(nodes)
        if stats["expanded"] & 1023 == 0 and (
                time.perf_counter() > deadline or len(nodes) > MAX_STATES):
            raise _Timeout
        ng = g + 1
        for child, ce, mv, hc in C.successors(s, e, h, first and g == 0):
            old = nodes.get(child)
            if old is not None and old[0] <= ng:
                continue
            nodes[child] = (ng, ce, hc, s, mv)
            counter += 1
            heapq.heappush(heap, (ng + WEIGHT * hc, ng, counter, child))
    return None


def solve(level: Level, opts: Options = DEFAULT, time_limit: float = 55.0,
          verbose=None) -> SolveResult:
    t0 = time.perf_counter()
    C = Compiled(level, opts)
    stats = {"expanded": 0, "phases": 0}
    deadline = t0 + time_limit

    pos = list(C.start)
    for i in C.targets:
        if C.dist[i][pos[i]] >= INF:
            stats["reason"] = f"block {level.blocks[i].id} can never reach a gate"
            return SolveResult(UNSOLVABLE, [], stats)
    if opts.initial_exit_check:
        exited = C.cascade(pos, 0)
        base = exited
    else:
        # blocks already resting on a gate leave for free after the first slide;
        # only exits beyond those count as progress
        exited = 0
        base = C.cascade(list(pos), 0)
    state = C.key(tuple(pos))

    path = []
    first = True
    try:
        while not C.is_goal(state):
            hit = _next_exit(C, state, exited, base, first, deadline, stats)
            if hit is None:
                stats["seconds"] = round(time.perf_counter() - t0, 3)
                stats["reason"] = "no block can ever leave again"
                return SolveResult(UNSOLVABLE, [], stats)
            state, exited, part = hit
            path.extend(part)
            base = exited
            first = False
            stats["phases"] += 1
            if verbose:
                verbose(f"phase {stats['phases']}: +{len(part)} moves, "
                        f"{exited} blocks out, expanded={stats['expanded']}")
    except _Timeout:
        stats["seconds"] = round(time.perf_counter() - t0, 3)
        return SolveResult(TIMEOUT, [], stats)

    stats["seconds"] = round(time.perf_counter() - t0, 3)
    return SolveResult(SOLVED, C.output_moves(path), stats)

"""Complete solver: A* with an admissible heuristic.

Finds a shortest solution (fewest slides) or proves there is none.

  state      tuple of block positions (-1 = left the board); the ice counter is
             just the number of -1 entries, so it needs no extra state
  successor  every legal slide, except that a slide which lets a block leave
             replaces all others (see Compiled.successors)
  heuristic  sum over remaining blocks of the fewest slides each would need
             alone on an empty board (precomputed in engine.py). Consistent,
             so the first time the goal is popped its cost is optimal.
  merging    states that differ only by swapping identical blocks are one state
"""
from __future__ import annotations

import heapq
import time

from engine import INF, Compiled
from level import Level
from rules import DEFAULT, Options
from solvers.common import SOLVED, TIMEOUT, UNSOLVABLE, SolveResult

MAX_STATES = 3_000_000   # give up (as TIMEOUT) rather than exhaust memory


def solve(level: Level, opts: Options = DEFAULT, time_limit: float = 55.0,
          weight: float = 1.0, verbose=None, upper_bound: int | None = None) -> SolveResult:
    """A* search. weight > 1 gives weighted A* (faster, no longer optimal).

    With upper_bound = L, only solutions shorter than L are searched for, and
    UNSOLVABLE then means "no solution shorter than L" (not "no solution").
    """
    t0 = time.perf_counter()
    C = Compiled(level, opts)
    stats = {"expanded": 0, "generated": 0, "compile_s": round(time.perf_counter() - t0, 3)}

    pos, exited0 = list(C.start), 0
    for i in C.targets:
        if C.dist[i][pos[i]] >= INF:
            stats["reason"] = f"block {level.blocks[i].id} can never reach a gate"
            return SolveResult(UNSOLVABLE, [], stats)
    if opts.initial_exit_check:          # blocks already resting on gates leave first
        exited0 = C.cascade(pos, 0)
    start = C.key(tuple(pos))

    h0 = C.heuristic(start)
    stats["h_start"] = h0
    if upper_bound is not None and h0 >= upper_bound:
        stats["reason"] = "no shorter solution exists"
        return SolveResult(UNSOLVABLE, [], stats)
    # state -> (g, exited, h, parent state, move)
    nodes = {start: (0, exited0, h0, None, None)}
    counter = 0
    heap = [(weight * h0, 0, counter, start)]
    deadline = t0 + time_limit

    while heap:
        _, neg_g, _, state = heapq.heappop(heap)
        g, exited, h, parent, move = nodes[state]
        if -neg_g != g:
            continue                      # stale heap entry; a cheaper path was found
        if h == 0 and C.is_goal(state):
            path = []
            while state is not None:
                _, _, _, parent_state, mv = nodes[state]
                if mv is not None:
                    path.append(mv)
                state = parent_state
            path.reverse()
            stats["seconds"] = round(time.perf_counter() - t0, 3)
            stats["states"] = len(nodes)
            return SolveResult(SOLVED, C.output_moves(path), stats)

        stats["expanded"] += 1
        if stats["expanded"] & 1023 == 0:
            if time.perf_counter() > deadline or len(nodes) > MAX_STATES:
                stats["seconds"] = round(time.perf_counter() - t0, 3)
                stats["states"] = len(nodes)
                return SolveResult(TIMEOUT, [], stats)
            if verbose and stats["expanded"] % 100000 == 0:
                verbose(f"expanded={stats['expanded']} open={len(heap)} g={g}")

        ng = g + 1
        for child, c_exited, mv, hc in C.successors(state, exited, h, g == 0):
            stats["generated"] += 1
            if upper_bound is not None and ng + hc >= upper_bound:
                continue                  # cannot beat the solution we already have
            old = nodes.get(child)
            if old is not None and old[0] <= ng:
                continue
            nodes[child] = (ng, c_exited, hc, state, mv)
            counter += 1
            heapq.heappush(heap, (ng + weight * hc, -ng, counter, child))

    stats["seconds"] = round(time.perf_counter() - t0, 3)
    stats["reason"] = ("no shorter solution exists" if upper_bound is not None
                       else "search space exhausted")
    return SolveResult(UNSOLVABLE, [], stats)

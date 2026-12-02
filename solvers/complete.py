"""Complete solver: best-first search over the whole level (A*), anytime.

One algorithm, run in two passes so that big levels do not end in a timeout
just because proving optimality is expensive:

  1. Weighted A* (the estimate counts double). Finds a good answer quickly.
     It still visits every reachable state if it has to, so if it finishes
     without a solution the level is genuinely UNSOLVABLE.
  2. Plain A* with the answer from pass 1 as an upper bound: only solutions
     that are strictly shorter are searched for. If it finishes, the answer is
     provably the shortest. If time runs out first, the pass-1 answer is
     returned, valid but not proven shortest.

This is deliberately a different idea from solvers.fast, which never searches
the whole level at once and instead commits to one exit at a time.
"""
from __future__ import annotations

import time

from level import Level
from rules import DEFAULT, Options
from solvers import astar
from solvers.common import SOLVED, TIMEOUT, UNSOLVABLE, SolveResult

QUICK_WEIGHT = 2.0       # pass 1: estimate counts double (levels solved fine at 2-3)
QUICK_SHARE = 0.75       # pass 1 may use at most this share of the time budget


def solve(level: Level, opts: Options = DEFAULT, time_limit: float = 55.0,
          verbose=None) -> SolveResult:
    t0 = time.perf_counter()
    quick = astar.solve(level, opts, time_limit * QUICK_SHARE,
                        weight=QUICK_WEIGHT, verbose=verbose)
    stats = {"quick_moves": len(quick.moves),
             "quick_expanded": quick.stats.get("expanded"),
             "quick_seconds": quick.stats.get("seconds")}
    if quick.status != SOLVED:
        quick.stats.update(stats)
        return quick                  # UNSOLVABLE is proven; TIMEOUT is final

    remaining = time_limit - (time.perf_counter() - t0)
    if remaining <= 0.5:
        stats["optimal"] = False
        return SolveResult(SOLVED, quick.moves, stats)

    better = astar.solve(level, opts, remaining, verbose=verbose,
                         upper_bound=len(quick.moves))
    stats["optimal_expanded"] = better.stats.get("expanded")
    stats["seconds"] = round(time.perf_counter() - t0, 3)
    if better.status == SOLVED:       # found a shorter one, proven shortest
        stats["optimal"] = True
        return SolveResult(SOLVED, better.moves, stats)
    if better.status == UNSOLVABLE:   # nothing shorter exists
        stats["optimal"] = True
        return SolveResult(SOLVED, quick.moves, stats)
    assert better.status == TIMEOUT
    stats["optimal"] = False          # out of time: valid but maybe not shortest
    return SolveResult(SOLVED, quick.moves, stats)

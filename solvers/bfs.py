"""Reference solver: plain breadth-first search on top of rules.py.

Deliberately simple and slow: no pruning, no merging of identical blocks, no
heuristic. It exists to cross-check the optimised solver (same optimal length)
on small levels, so it shares as little code as possible with engine.py.
"""
from __future__ import annotations

import time
from collections import deque

from level import Level
from rules import (DEFAULT, Options, apply_move, generate_moves, initial_state,
                   is_won, to_output)
from solvers.common import SOLVED, TIMEOUT, UNSOLVABLE, SolveResult


def solve(level: Level, opts: Options = DEFAULT, time_limit: float = 55.0,
          verbose=None) -> SolveResult:
    t0 = time.perf_counter()
    start = initial_state(level, opts)
    parent = {start: None}          # state -> (previous state, (block index, x, y))
    queue = deque([start])
    expanded = 0
    while queue:
        state = queue.popleft()
        if is_won(level, state):
            path = []
            while parent[state] is not None:
                state, mv = parent[state]
                path.append(mv)
            path.reverse()
            moves = []
            for i, x, y in path:
                px, py = to_output(level, i, x, y, opts)
                moves.append((level.blocks[i].id, px, py))
            return SolveResult(SOLVED, moves, {
                "expanded": expanded, "seconds": round(time.perf_counter() - t0, 3)})
        expanded += 1
        if expanded & 255 == 0 and time.perf_counter() - t0 > time_limit:
            return SolveResult(TIMEOUT, [], {"expanded": expanded})
        for i, nx, ny in generate_moves(level, state):
            child, _ = apply_move(level, state, i, nx, ny, opts)
            if child not in parent:
                parent[child] = (state, (i, nx, ny))
                queue.append(child)
    return SolveResult(UNSOLVABLE, [], {"expanded": expanded,
                                        "seconds": round(time.perf_counter() - t0, 3)})

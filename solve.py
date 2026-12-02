"""Command-line entry point.

    python solve.py <level.txt> [--solver complete|fast] [--verbose]

Only the answer goes to stdout:
    STATUS: SOLVED | UNSOLVABLE | TIMEOUT
    MOVES: <N>
    <block_id> <x> <y>      (one line per slide, only when SOLVED)
Everything else (logs, statistics) goes to stderr.
"""
from __future__ import annotations

import argparse
import sys

from level import LevelFormatError, check_against_tables, load_level
from rules import DEFAULT, Options
from solvers import astar, bfs, complete, fast
from solvers.common import TIMEOUT, SolveResult

SOLVERS = {"complete": complete, "fast": fast, "astar": astar, "bfs": bfs}


def run(level, solver: str, opts: Options, time_limit: float, verbose) -> SolveResult:
    return SOLVERS[solver].solve(level, opts, time_limit, verbose=verbose)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Solve a sliding-block gate puzzle.")
    ap.add_argument("level", help="path to a level in the ASCII format")
    ap.add_argument("--solver", default="complete", choices=list(SOLVERS),
                    help="complete = A* over the whole level, shortest answer when time "
                         "allows; fast = commits to one exit at a time, quick but not "
                         "always shortest; astar = plain optimal A*; bfs = slow reference")
    ap.add_argument("--verbose", action="store_true", help="print statistics to stderr")
    ap.add_argument("--time-limit", type=float, default=55.0,
                    help="seconds before giving up with STATUS: TIMEOUT (default 55)")
    ap.add_argument("--exit-fit", choices=["bbox", "cells"], default=DEFAULT.exit_fit)
    ap.add_argument("--anchor", choices=["bbox", "first_cell"], default=DEFAULT.anchor)
    ap.add_argument("--initial-exit-check", action="store_true")
    args = ap.parse_args(argv)

    log = (lambda msg: print(msg, file=sys.stderr)) if args.verbose else None
    opts = Options(exit_fit=args.exit_fit, anchor=args.anchor,
                   initial_exit_check=args.initial_exit_check)
    try:
        level = load_level(args.level)
    except (OSError, LevelFormatError) as exc:
        print(f"error: cannot read level: {exc}", file=sys.stderr)
        return 2
    if log:
        for problem in check_against_tables(level):
            log(f"warning: grid and helper table disagree: {problem}")
        log(f"level {level.w}x{level.h}, {len(level.blocks)} blocks, "
            f"{len(level.gates)} gates, solver={args.solver}")

    result = run(level, args.solver, opts, args.time_limit, log)
    sys.stdout.write(result.format())
    if log:
        log(f"status={result.status} moves={len(result.moves)} stats={result.stats}")
    return 0 if result.status != TIMEOUT else 1


if __name__ == "__main__":
    sys.exit(main())

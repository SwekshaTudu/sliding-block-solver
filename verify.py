"""Independent checker for solver output.

Replays a solver's stdout against the rules in rules.py and reports whether
the move list really solves the level.

    python verify.py levels/test1.txt out.txt
    python solve.py levels/test1.txt | python verify.py levels/test1.txt -
    python verify.py levels/test1.txt out.txt --show     # print the board after each move

Exit code: 0 = valid solution, 1 = invalid, 2 = status was UNSOLVABLE/TIMEOUT
(nothing to replay, so nothing is verified).
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field

from level import Level, load_level
from rules import (DEFAULT, IllegalMove, Options, apply_move, from_output,
                   initial_state, is_won, render)


@dataclass
class Result:
    valid: bool | None              # None = status was not SOLVED, nothing to check
    status: str = ""
    message: str = ""
    moves: int = 0
    warnings: list = field(default_factory=list)
    trace: list = field(default_factory=list)   # (move text, ids that left, picture)


def parse_output(text: str):
    """Return (status, declared_move_count, [(id, x, y), ...])."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines or not lines[0].upper().startswith("STATUS:"):
        raise ValueError("first line must be 'STATUS: ...'")
    status = lines[0].split(":", 1)[1].strip().upper()
    if status != "SOLVED":
        return status, None, []
    if len(lines) < 2 or not lines[1].upper().startswith("MOVES:"):
        raise ValueError("second line must be 'MOVES: <N>'")
    try:
        declared = int(lines[1].split(":", 1)[1])
    except ValueError:
        raise ValueError(f"bad MOVES line: {lines[1]!r}")
    moves = []
    for ln in lines[2:]:
        parts = ln.split()
        if len(parts) != 3:
            raise ValueError(f"bad move line (want '<id> <x> <y>'): {ln!r}")
        try:
            moves.append((parts[0], int(parts[1]), int(parts[2])))
        except ValueError:
            raise ValueError(f"bad coordinates in move line: {ln!r}")
    return status, declared, moves


def verify(level: Level, output_text: str, opts: Options = DEFAULT,
           show: bool = False) -> Result:
    try:
        status, declared, moves = parse_output(output_text)
    except ValueError as exc:
        return Result(False, message=f"malformed output: {exc}")
    res = Result(None, status=status)
    if status != "SOLVED":
        res.message = f"status is {status}; nothing to verify"
        return res
    if declared != len(moves):
        return Result(False, status, f"MOVES says {declared} but {len(moves)} move lines follow")

    state = initial_state(level, opts)
    won_at = 0 if is_won(level, state) else None   # 0 = nothing needs to leave
    for n, (bid, x, y) in enumerate(moves, 1):
        if bid not in level.index:
            return Result(False, status, f"move {n}: unknown block id {bid!r}", n - 1)
        idx = level.index[bid]
        nx, ny = from_output(level, idx, x, y, opts)
        try:
            state, left = apply_move(level, state, idx, nx, ny, opts)
        except IllegalMove as exc:
            return Result(False, status, f"move {n} ({bid} {x} {y}): {exc}", n - 1,
                          trace=res.trace)
        res.trace.append((f"{bid} {x} {y}", left, render(level, state) if show else ""))
        if won_at is None and is_won(level, state):
            won_at = n
    res.moves = len(moves)
    if won_at is None:
        res.valid = False
        res.message = "all moves were legal but the level is not solved at the end"
        return res
    res.valid = True
    res.message = f"valid: solved in {len(moves)} moves"
    if won_at < len(moves):
        res.warnings.append(
            f"level was already solved after move {won_at}; "
            f"{len(moves) - won_at} extra move(s) follow")
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Verify a solver's output against a level.")
    ap.add_argument("level")
    ap.add_argument("output", nargs="?", default="-", help="solver stdout file, or - for stdin")
    ap.add_argument("--show", action="store_true", help="print the board after each move")
    ap.add_argument("--exit-fit", choices=["bbox", "cells"], default=DEFAULT.exit_fit)
    ap.add_argument("--anchor", choices=["bbox", "first_cell"], default=DEFAULT.anchor)
    ap.add_argument("--initial-exit-check", action="store_true")
    args = ap.parse_args(argv)

    opts = Options(exit_fit=args.exit_fit, anchor=args.anchor,
                   initial_exit_check=args.initial_exit_check)
    level = load_level(args.level)
    if args.output == "-":
        text = sys.stdin.read()
    else:
        with open(args.output, encoding="utf-8") as fh:
            text = fh.read()
    res = verify(level, text, opts, show=args.show)

    if args.show:
        print(render(level, initial_state(level, opts)))
        for move, left, picture in res.trace:
            print(f"\nmove: {move}" + (f"   -> left: {' '.join(left)}" if left else ""))
            print(picture)
        print()
    for w in res.warnings:
        print(f"warning: {w}", file=sys.stderr)
    print(("VALID" if res.valid else "INVALID" if res.valid is False else "UNVERIFIED")
          + f": {res.message}")
    return 0 if res.valid else 1 if res.valid is False else 2


if __name__ == "__main__":
    sys.exit(main())

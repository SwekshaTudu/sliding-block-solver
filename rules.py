"""Reference implementation of the game rules.

This module favours clarity over speed. The verifier uses it directly and the
solvers are tested against it. Rules implemented:

* A move slides one block any distance along a straight line (horizontal or
  vertical) until it would hit a wall, another block or the board edge.
  The block may stop at any free position along the way.
* After every move, blocks resting on a matching gate leave immediately.
  Leaving can unlock ice blocks, so exits repeat until nothing changes.
* Ice (iN): a block can neither move nor exit until N other blocks have left.
* Directional ('-' / '|'): a block may only slide horizontally / vertically.
* Win: every block whose colour has at least one gate has left the board.
"""
from __future__ import annotations

from dataclasses import dataclass

from level import Level


@dataclass(frozen=True)
class Options:
    """Interpretations the assignment text leaves open (see README)."""
    exit_fit: str = "bbox"           # "bbox": whole bounding box must fit the gate
                                     # "cells": only the cells touching the border
    anchor: str = "first_cell"       # printed (x, y) = first occupied cell in reading order
                                     # (top-most, then left-most: where the modifier tag sits)
                                     # or "bbox" = top-left corner of the bounding box.
                                     # Only RA_BR blocks differ between the two.
    initial_exit_check: bool = False  # also run the exit check before the first move


DEFAULT = Options()


@dataclass(frozen=True)
class State:
    pos: tuple        # per block: (x, y) of the bbox top-left, or None once exited
    exited: int = 0   # how many blocks have left (drives ice)


class IllegalMove(ValueError):
    pass


DIRECTIONS = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}


# ---------------------------------------------------------------- geometry

def cells_at(block, x, y):
    return [(x + dx, y + dy) for dx, dy in block.cells]


def active(state: State):
    return [i for i, p in enumerate(state.pos) if p is not None]


def occupancy(level: Level, state: State, skip: int | None = None) -> dict:
    """Map cell -> block index for every block still on the board."""
    occ = {}
    for i in active(state):
        if i == skip:
            continue
        x, y = state.pos[i]
        for c in cells_at(level.blocks[i], x, y):
            occ[c] = i
    return occ


# ----------------------------------------------------------------- exiting

def can_exit(level: Level, idx: int, x: int, y: int, exited: int,
             opts: Options = DEFAULT) -> bool:
    """Would block idx, resting with its bbox top-left at (x, y), leave now?"""
    b = level.blocks[idx]
    if exited < b.ice:
        return False
    for g in level.gates:
        if g.color != b.color:
            continue
        if g.side == "t":
            flush, axis_cells = y == 0, [x + dx for dx, dy in b.cells if dy == 0]
            lo, hi = (x, x + b.w - 1)
        elif g.side == "b":
            flush, axis_cells = y + b.h == level.h, [x + dx for dx, dy in b.cells if dy == b.h - 1]
            lo, hi = (x, x + b.w - 1)
        elif g.side == "l":
            flush, axis_cells = x == 0, [y + dy for dx, dy in b.cells if dx == 0]
            lo, hi = (y, y + b.h - 1)
        else:
            flush, axis_cells = x + b.w == level.w, [y + dy for dx, dy in b.cells if dx == b.w - 1]
            lo, hi = (y, y + b.h - 1)
        if not flush:
            continue
        if opts.exit_fit == "cells":
            lo, hi = min(axis_cells), max(axis_cells)
        if g.start <= lo and hi <= g.end:
            return True
    return False


def resolve_exits(level: Level, state: State, opts: Options = DEFAULT):
    """Remove every block that can leave, repeating until stable.

    Returns (new_state, [ids of blocks that left, in order]).
    Exiting only frees space and raises the ice counter, so the end result does
    not depend on the order in which blocks are examined.
    """
    pos = list(state.pos)
    exited = state.exited
    left = []
    changed = True
    while changed:
        changed = False
        for i, p in enumerate(pos):
            if p is not None and can_exit(level, i, p[0], p[1], exited, opts):
                pos[i] = None
                exited += 1
                left.append(level.blocks[i].id)
                changed = True
    return State(tuple(pos), exited), left


def initial_state(level: Level, opts: Options = DEFAULT) -> State:
    state = State(tuple((b.x, b.y) for b in level.blocks), 0)
    if opts.initial_exit_check:
        state, _ = resolve_exits(level, state, opts)
    return state


def is_won(level: Level, state: State) -> bool:
    return all(state.pos[i] is None for i in level.targets)


# ------------------------------------------------------------------- moves

def check_move(level: Level, state: State, idx: int, nx: int, ny: int):
    """Return None if sliding block idx to bbox top-left (nx, ny) is legal,
    otherwise a string explaining why not."""
    b = level.blocks[idx]
    if state.pos[idx] is None:
        return f"block {b.id} has already left the board"
    if state.exited < b.ice:
        return f"block {b.id} is frozen ({state.exited}/{b.ice} exits so far)"
    x, y = state.pos[idx]
    dx, dy = nx - x, ny - y
    if dx == 0 and dy == 0:
        return f"block {b.id} does not move"
    if dx != 0 and dy != 0:
        return f"block {b.id}: a slide must be horizontal or vertical"
    if b.axis == "h" and dy != 0:
        return f"block {b.id} can only slide horizontally"
    if b.axis == "v" and dx != 0:
        return f"block {b.id} can only slide vertically"
    sx = (dx > 0) - (dx < 0)
    sy = (dy > 0) - (dy < 0)
    occ = occupancy(level, state, skip=idx)
    steps = abs(dx) + abs(dy)
    for s in range(1, steps + 1):
        px, py = x + sx * s, y + sy * s
        for cx, cy in cells_at(b, px, py):
            if not (0 <= cx < level.w and 0 <= cy < level.h):
                return f"block {b.id} would leave the board at ({cx},{cy})"
            if (cx, cy) in level.walls:
                return f"block {b.id} hits a wall at ({cx},{cy})"
            if (cx, cy) in occ:
                return (f"block {b.id} is blocked by block "
                        f"{level.blocks[occ[(cx, cy)]].id} at ({cx},{cy})")
    return None


def apply_move(level: Level, state: State, idx: int, nx: int, ny: int,
               opts: Options = DEFAULT):
    """Validate and perform a slide, then resolve exits.

    Returns (new_state, [ids that left]). Raises IllegalMove.
    """
    why = check_move(level, state, idx, nx, ny)
    if why:
        raise IllegalMove(why)
    pos = list(state.pos)
    pos[idx] = (nx, ny)
    return resolve_exits(level, State(tuple(pos), state.exited), opts)


def generate_moves(level: Level, state: State):
    """Yield every legal slide as (block index, new_x, new_y)."""
    occ_all = occupancy(level, state)
    for i in active(state):
        b = level.blocks[i]
        if state.exited < b.ice:
            continue
        x, y = state.pos[i]
        own = set(cells_at(b, x, y))
        for dx, dy in DIRECTIONS.values():
            if b.axis == "h" and dy != 0:
                continue
            if b.axis == "v" and dx != 0:
                continue
            px, py = x, y
            while True:
                px, py = px + dx, py + dy
                ok = True
                for c in cells_at(b, px, py):
                    if (not (0 <= c[0] < level.w and 0 <= c[1] < level.h)
                            or c in level.walls
                            or (c in occ_all and c not in own)):
                        ok = False
                        break
                if not ok:
                    break
                yield i, px, py


# ----------------------------------------------------- output coordinates

def to_output(level: Level, idx: int, x: int, y: int, opts: Options = DEFAULT):
    """Internal bbox top-left -> the (x, y) printed in a move line."""
    if opts.anchor == "first_cell":
        dx, dy = level.blocks[idx].first_cell
        return x + dx, y + dy
    return x, y


def from_output(level: Level, idx: int, x: int, y: int, opts: Options = DEFAULT):
    """(x, y) as printed in a move line -> internal bbox top-left."""
    if opts.anchor == "first_cell":
        dx, dy = level.blocks[idx].first_cell
        return x - dx, y - dy
    return x, y


# --------------------------------------------------------------- rendering

def render(level: Level, state: State) -> str:
    """ASCII picture of the board, gates shown on the border ring."""
    grid = [[" "] * (level.w + 2) for _ in range(level.h + 2)]
    for g in level.gates:
        for k in range(g.start, g.end + 1):
            if g.side == "t":
                grid[0][k + 1] = g.id
            elif g.side == "b":
                grid[level.h + 1][k + 1] = g.id
            elif g.side == "l":
                grid[k + 1][0] = g.id
            else:
                grid[k + 1][level.w + 1] = g.id
    for y in range(level.h):
        for x in range(level.w):
            grid[y + 1][x + 1] = "#" if (x, y) in level.walls else "."
    for i in active(state):
        x, y = state.pos[i]
        for cx, cy in cells_at(level.blocks[i], x, y):
            grid[cy + 1][cx + 1] = level.blocks[i].id
    return "\n".join(" ".join(row) for row in grid)

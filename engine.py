"""Precomputed tables that make the search fast.

rules.py is the readable reference. This module "compiles" a level into flat
lists so the search loop only does list lookups and integer bit operations.

A block position is a single int  p = y * W + x  (bbox top-left), or -1 once
the block has left the board.

Per block i the tables are:
  masks[i][p]    bitmask of the cells the block covers when placed at p
  step[i][d][p]  position after sliding one cell in direction d, or -1 if that
                 would leave the board or hit a wall
  exitpos[i][p]  True if resting at p lets the block leave (ignoring ice)
  dist[i][p]     fewest slides for this block alone, on an otherwise empty
                 board, to reach a position where it can leave (INF if never)

Search states are *canonical*: blocks that are interchangeable (same colour,
shape and modifiers) keep their positions sorted, so swapping two of them does
not create a new state. A move is recorded as (slot, old position, new
position, leaves); replay() turns such a path back into moves of real blocks.
"""
from __future__ import annotations

from collections import deque

from level import Level
from rules import DEFAULT, Options, can_exit, to_output

INF = 10 ** 6
LEFT, RIGHT, UP, DOWN = range(4)
DELTAS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class Compiled:
    def __init__(self, level: Level, opts: Options = DEFAULT):
        self.level = level
        self.opts = opts
        W, H = level.w, level.h
        self.W, self.H = W, H
        n = self.n = len(level.blocks)
        self.start = tuple(b.y * W + b.x for b in level.blocks)
        self.ice = [b.ice for b in level.blocks]
        self.targets = list(level.targets)
        target_set = set(level.targets)
        self.is_target = [i in target_set for i in range(n)]

        self.wallmask = 0
        for x, y in level.walls:
            self.wallmask |= 1 << (y * W + x)

        self.dirs = []
        for b in level.blocks:
            if b.axis == "h":
                self.dirs.append((LEFT, RIGHT))
            elif b.axis == "v":
                self.dirs.append((UP, DOWN))
            else:
                self.dirs.append((LEFT, RIGHT, UP, DOWN))

        self.masks, self.step, self.exitpos, self.dist = [], [], [], []
        for i, b in enumerate(level.blocks):
            valid = [False] * (W * H)
            masks = [0] * (W * H)
            for y in range(H):
                for x in range(W):
                    if x + b.w > W or y + b.h > H:
                        continue
                    cells = [(x + dx, y + dy) for dx, dy in b.cells]
                    if any(c in level.walls for c in cells):
                        continue
                    p = y * W + x
                    valid[p] = True
                    m = 0
                    for cx, cy in cells:
                        m |= 1 << (cy * W + cx)
                    masks[p] = m
            step = [[-1] * (W * H) for _ in range(4)]
            for y in range(H):
                for x in range(W):
                    p = y * W + x
                    if not valid[p]:
                        continue
                    for d, (dx, dy) in enumerate(DELTAS):
                        nx, ny = x + dx, y + dy
                        if 0 <= nx < W and 0 <= ny < H and valid[ny * W + nx]:
                            step[d][p] = ny * W + nx
            exitpos = [False] * (W * H)
            for y in range(H):
                for x in range(W):
                    p = y * W + x
                    if valid[p] and can_exit(level, i, x, y, 10 ** 9, opts):
                        exitpos[p] = True
            self.masks.append(masks)
            self.step.append(step)
            self.exitpos.append(exitpos)
            self.dist.append(self._distances(valid, step, exitpos, self.dirs[i]))

        # blocks that are interchangeable (same colour, shape and modifiers)
        buckets = {}
        for i, b in enumerate(level.blocks):
            buckets.setdefault((b.color, b.cells, b.axis, b.ice), []).append(i)
        self.groups = [g for g in buckets.values() if len(g) > 1]
        self.group_of = [-1] * n
        for gid, g in enumerate(self.groups):
            for i in g:
                self.group_of[i] = gid

    @staticmethod
    def _distances(valid, step, exitpos, dirs):
        """Reverse BFS over one block's position graph; slides are symmetric."""
        dist = [INF] * len(valid)
        queue = deque()
        for p, ok in enumerate(exitpos):
            if ok:
                dist[p] = 0
                queue.append(p)
        while queue:
            p = queue.popleft()
            for d in dirs:
                q = step[d][p]
                while q >= 0:
                    if dist[q] == INF:
                        dist[q] = dist[p] + 1
                        queue.append(q)
                    q = step[d][q]
        return dist

    # ------------------------------------------------------------ states

    def key(self, state: tuple) -> tuple:
        """Canonical form: positions inside each group of identical blocks sorted."""
        if not self.groups:
            return state
        k = list(state)
        for g in self.groups:
            vals = sorted(state[i] for i in g)
            for i, v in zip(g, vals):
                k[i] = v
        return tuple(k)

    def replace(self, state: tuple, i: int, new: int) -> tuple:
        """Canonical state after block i (an active block) takes position `new`."""
        gid = self.group_of[i]
        if gid < 0:
            return state[:i] + (new,) + state[i + 1:]
        idxs = self.groups[gid]
        vals = [state[j] for j in idxs]
        vals[vals.index(state[i])] = new
        vals.sort()
        k = list(state)
        for j, v in zip(idxs, vals):
            k[j] = v
        return tuple(k)

    def heuristic(self, state: tuple) -> int:
        """Sum of single-block distances: never overestimates (a move moves one block)."""
        dist = self.dist
        return sum(dist[i][state[i]] for i in self.targets if state[i] >= 0)

    def is_goal(self, state: tuple) -> bool:
        return all(state[i] < 0 for i in self.targets)

    def cascade(self, pos: list, exited: int) -> int:
        """Remove every block that can leave; repeat while ice keeps unlocking."""
        exitpos, ice = self.exitpos, self.ice
        changed = True
        while changed:
            changed = False
            for j, pj in enumerate(pos):
                if pj >= 0 and exitpos[j][pj] and exited >= ice[j]:
                    pos[j] = -1
                    exited += 1
                    changed = True
        return exited

    def successors(self, state: tuple, exited: int, h: int, root: bool):
        """Return [(child_state, child_exited, move, child_h), ...] for a state.

        h is the heuristic value of `state`; children update it incrementally.

        Pruning: if some slide makes a block leave, that slide alone is
        returned. Taking an exit immediately never hurts: the block must leave
        anyway, and an empty cell can only make other slides easier.

        Not applied at the root. There, blocks that already rest on a gate
        (possible when the exit check is not run before the first move) leave
        for free after any first slide, so "this block must spend a move to
        leave" is false and pruning would discard shorter solutions.
        """
        masks, step, exitpos, ice, dirs = self.masks, self.step, self.exitpos, self.ice, self.dirs
        dist, is_target, replace = self.dist, self.is_target, self.replace
        occ = self.wallmask
        for i, p in enumerate(state):
            if p >= 0:
                occ |= masks[i][p]
        out = []
        for i, p in enumerate(state):
            if p < 0 or exited < ice[i]:
                continue
            others = occ ^ masks[i][p]
            mi, ei, di = masks[i], exitpos[i], dist[i]
            for d in dirs[i]:
                nxt = step[i][d]
                q = nxt[p]
                while q >= 0 and not (mi[q] & others):
                    if ei[q]:
                        child = self._leave(state, exited, i, p, q)
                        if not root:
                            return [child]
                        out.append(child)
                    elif root:
                        out.append(self._leave(state, exited, i, p, q, stays=True))
                    else:
                        hc = h - di[p] + di[q] if is_target[i] else h
                        out.append((replace(state, i, q), exited, (i, p, q, False), hc))
                    q = nxt[q]
        return out

    def _leave(self, state, exited, i, p, q, stays=False):
        """Child after block i slides p -> q, then every block that can leave does.
        With stays=True the slid block itself does not leave (root moves, where
        blocks already resting on a gate may leave for free)."""
        pos = list(state)
        if stays:
            pos[i] = q
        else:
            pos[i] = -1
            exited += 1
        exited = self.cascade(pos, exited)
        child = self.key(tuple(pos))
        return child, exited, (i, p, q, not stays), self.heuristic(child)

    # ------------------------------------------------------------ results

    def replay(self, path, initial_exit_check: bool):
        """Turn a path of canonical moves into [(block index, new position), ...]
        for the real blocks, by following the real board alongside."""
        cur = list(self.start)
        exited = self.cascade(cur, 0) if initial_exit_check else 0
        out = []
        first = True
        for i, p, q, leaves in path:
            gid = self.group_of[i]
            members = self.groups[gid] if gid >= 0 else (i,)
            j = next(m for m in members if cur[m] == p)
            out.append((j, q))
            if leaves:
                cur[j] = -1
                exited += 1
            else:
                cur[j] = q
            if leaves or first:
                exited = self.cascade(cur, exited)
            first = False
        return out

    def to_xy(self, p: int):
        return p % self.W, p // self.W

    def output_moves(self, path):
        """Canonical path -> [(block id, x, y)] in the coordinates the output uses."""
        opts = self.opts
        moves = []
        for j, q in self.replay(path, opts.initial_exit_check):
            x, y = to_output(self.level, j, *self.to_xy(q), opts)
            moves.append((self.level.blocks[j].id, x, y))
        return moves

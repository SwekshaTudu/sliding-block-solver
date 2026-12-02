"""Random level generator used by the tests (and handy for stress runs).

random_level(rng, ...) returns level text in the ASCII format, so generated
levels also exercise the parser.
"""
from __future__ import annotations

SHAPES = {
    "1x1": [(0, 0)],
    "2x1": [(0, 0), (1, 0)],
    "1x2": [(0, 0), (0, 1)],
    "2x2": [(0, 0), (1, 0), (0, 1), (1, 1)],
    "RA_TL": [(0, 0), (1, 0), (0, 1)],
    "RA_TR": [(0, 0), (1, 0), (1, 1)],
    "RA_BL": [(0, 0), (0, 1), (1, 1)],
    "RA_BR": [(1, 0), (0, 1), (1, 1)],
}
BLOCK_IDS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GATE_IDS = "abcdefghijklmnopqrstuvwxyz"


def random_level(rng, w=None, h=None, n_blocks=None, colors="YRP", walls=True,
                 modifiers=True, max_shape=None, extra_gates=3, min_gate_len=1) -> str:
    w = w or rng.randint(3, 5)
    h = h or rng.randint(3, 5)
    n_blocks = n_blocks or rng.randint(2, 5)
    shape_names = list(SHAPES)
    if max_shape:
        shape_names = shape_names[:max_shape]

    wall_cells = set()
    if walls:
        for _ in range(rng.randint(0, max(1, w * h // 8))):
            wall_cells.add((rng.randrange(w), rng.randrange(h)))

    taken = set(wall_cells)
    blocks = []     # (id, color, cells)
    for bid in BLOCK_IDS[:n_blocks]:
        for _ in range(40):
            name = rng.choice(shape_names)
            cells = SHAPES[name]
            bw = max(dx for dx, _ in cells) + 1
            bh = max(dy for _, dy in cells) + 1
            if bw > w or bh > h:
                continue
            x, y = rng.randrange(w - bw + 1), rng.randrange(h - bh + 1)
            placed = [(x + dx, y + dy) for dx, dy in cells]
            if any(c in taken for c in placed):
                continue
            taken.update(placed)
            blocks.append((bid, rng.choice(colors), placed))
            break

    color = [["."] * (w + 2) for _ in range(h + 2)]
    ids = [["."] * (w + 2) for _ in range(h + 2)]
    mods = [["."] * (w + 2) for _ in range(h + 2)]
    for x, y in wall_cells:
        color[y + 1][x + 1] = ids[y + 1][x + 1] = mods[y + 1][x + 1] = "#"
    for bid, col, cells in blocks:
        for x, y in cells:
            color[y + 1][x + 1] = col
            ids[y + 1][x + 1] = bid
        if modifiers and rng.random() < 0.25:
            top = min(cells, key=lambda c: (c[1], c[0]))
            tag = rng.choice(["-", "|", "i1", "i2"])
            mods[top[1] + 1][top[0] + 1] = tag

    used = sorted({col for _, col, _ in blocks})
    gate_ids = iter(GATE_IDS)
    arrow = {"t": "^", "b": "v", "l": "<", "r": ">"}
    occupied = set()
    for _ in range(rng.randint(len(used), len(used) + extra_gates) * (1 if extra_gates <= 3 else 3)):
        side = rng.choice("tblr")
        span = w if side in "tb" else h
        length = rng.randint(min(min_gate_len, span), min(3, span))
        start = rng.randrange(span - length + 1)
        cells = [(side, start + k) for k in range(length)]
        if any(c in occupied for c in cells):
            continue
        occupied.update(cells)
        gid, col = next(gate_ids), rng.choice(used)
        for _, pos in cells:
            if side == "t":
                r, c = 0, pos + 1
            elif side == "b":
                r, c = h + 1, pos + 1
            elif side == "l":
                r, c = pos + 1, 0
            else:
                r, c = pos + 1, w + 1
            ids[r][c], color[r][c], mods[r][c] = gid, col, arrow[side]

    def grid(g):
        return "\n".join(" ".join(row) for row in g)

    return (f"ASCII\nw={w}\nh={h}\n\nCOLOR:\n{grid(color)}\n\nID:\n{grid(ids)}\n\n"
            f"MODIFIERS:\n{grid(mods)}\n")

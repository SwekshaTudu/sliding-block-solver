"""Level parsing for the sliding-block puzzle.

A level file holds three stacked grids (COLOR, ID, MODIFIERS), each
(h + 2) rows by (w + 2) columns: the board interior plus a one-cell border
ring that carries the gates. The optional BLOCKS / EXITS tables are parsed
only so that the grids can be cross-checked against them.

Coordinates: (0, 0) is the top-left interior cell, x grows right, y grows down.
A block's position is the top-left corner of its bounding box.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


class LevelFormatError(ValueError):
    """The level text is malformed."""


@dataclass(frozen=True)
class Block:
    id: str
    color: str
    cells: tuple          # ((dx, dy), ...) relative to the bbox top-left, reading order
    x: int                # initial bbox top-left
    y: int
    w: int                # bbox size
    h: int
    axis: str | None      # 'h' = horizontal only, 'v' = vertical only, None = free
    ice: int              # frozen until this many other blocks have exited

    @property
    def first_cell(self):
        """Offset of the top-most, then left-most cell (where the tag sits)."""
        return self.cells[0]


@dataclass(frozen=True)
class Gate:
    id: str
    color: str
    side: str             # 't', 'b', 'l' or 'r'
    start: int            # x of the first gate cell (t/b) or y (l/r)
    length: int

    @property
    def end(self) -> int:
        return self.start + self.length - 1


@dataclass(frozen=True)
class Level:
    w: int
    h: int
    walls: frozenset
    blocks: tuple
    gates: tuple
    declared_blocks: tuple = ()   # rows of the optional BLOCKS table
    declared_exits: tuple = ()    # rows of the optional EXITS table
    index: dict = field(default_factory=dict, compare=False, repr=False)
    targets: tuple = field(default=(), compare=False, repr=False)

    def __post_init__(self):
        object.__setattr__(self, "index", {b.id: i for i, b in enumerate(self.blocks)})
        gate_colors = {g.color for g in self.gates}
        object.__setattr__(
            self, "targets",
            tuple(i for i, b in enumerate(self.blocks) if b.color in gate_colors))


_SECTION = re.compile(r"^(COLOR|ID|MODIFIERS|BLOCKS|EXITS)\s*:(.*)$", re.I)
_DIM = re.compile(r"^(w|h)\s*=\s*(\d+)\s*$", re.I)


def _tokens(line: str, ncols: int, modifiers: bool) -> list:
    """Split one grid row into cells. Accepts 'a b c' and compact 'abc' rows."""
    if re.search(r"\s", line):
        toks = line.split()
    elif modifiers:
        toks = re.findall(r"i\d+|.", line)
    else:
        toks = list(line)
    if len(toks) != ncols:
        raise LevelFormatError(
            f"grid row has {len(toks)} cells, expected {ncols}: {line!r}")
    return toks


def _parse_modifier(token: str):
    """Return (axis, ice) from a tag such as 'i2', '-', '|' (or a combination)."""
    ice = 0
    axis = None
    m = re.search(r"i(\d+)", token)
    if m:
        ice = int(m.group(1))
    if "-" in token:
        axis = "h"
    if "|" in token:
        axis = "v" if axis is None else axis
    return axis, ice


def parse_level(text: str) -> Level:
    dims = {}
    sections: dict = {}
    current = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        m = _DIM.match(line)
        if m:
            dims[m.group(1).lower()] = int(m.group(2))
            continue
        m = _SECTION.match(line)
        if m:
            current = m.group(1).upper()
            sections[current] = []
            continue
        if line.upper().startswith("ASCII"):
            continue
        if current is not None and not line.startswith("("):
            sections[current].append(line)

    if "w" not in dims or "h" not in dims:
        raise LevelFormatError("missing w= / h= lines")
    w, h = dims["w"], dims["h"]
    for name in ("COLOR", "ID", "MODIFIERS"):
        if name not in sections:
            raise LevelFormatError(f"missing {name} grid")
        if len(sections[name]) != h + 2:
            raise LevelFormatError(
                f"{name} grid has {len(sections[name])} rows, expected {h + 2}")

    color = [_tokens(r, w + 2, False) for r in sections["COLOR"]]
    ids = [_tokens(r, w + 2, False) for r in sections["ID"]]
    mods = [_tokens(r, w + 2, True) for r in sections["MODIFIERS"]]

    walls = set()
    cells_of: dict = {}
    for y in range(h):
        for x in range(w):
            c, i, m = color[y + 1][x + 1], ids[y + 1][x + 1], mods[y + 1][x + 1]
            if "#" in (c, i, m):
                walls.add((x, y))
            elif i != ".":
                cells_of.setdefault(i, []).append((x, y))

    blocks = []
    for bid in sorted(cells_of):
        cells = cells_of[bid]
        colors = {color[y + 1][x + 1] for x, y in cells}
        if len(colors) != 1 or colors & {".", "#"}:
            raise LevelFormatError(f"block {bid} has inconsistent colours {colors}")
        x0 = min(x for x, _ in cells)
        y0 = min(y for _, y in cells)
        rel = tuple(sorted(((x - x0, y - y0) for x, y in cells), key=lambda c: (c[1], c[0])))
        axis, ice = None, 0
        for x, y in cells:
            tok = mods[y + 1][x + 1]
            if tok != ".":
                a, n = _parse_modifier(tok)
                axis = a or axis
                ice = max(ice, n)
        blocks.append(Block(
            id=bid, color=colors.pop(), cells=rel, x=x0, y=y0,
            w=max(dx for dx, _ in rel) + 1, h=max(dy for _, dy in rel) + 1,
            axis=axis, ice=ice))

    borders = {
        "t": [(x, ids[0][x + 1], color[0][x + 1]) for x in range(w)],
        "b": [(x, ids[h + 1][x + 1], color[h + 1][x + 1]) for x in range(w)],
        "l": [(y, ids[y + 1][0], color[y + 1][0]) for y in range(h)],
        "r": [(y, ids[y + 1][w + 1], color[y + 1][w + 1]) for y in range(h)],
    }
    gates = tuple(
        Gate(id=g[0], color=g[1], side=s, start=g[2], length=g[3])
        for s in ("t", "b", "l", "r")
        for g in _gate_runs(borders[s]))

    declared_blocks = tuple(tuple(r.split()) for r in sections.get("BLOCKS", []))
    declared_exits = tuple(tuple(r.split()) for r in sections.get("EXITS", []))
    return Level(w=w, h=h, walls=frozenset(walls), blocks=tuple(blocks), gates=gates,
                 declared_blocks=declared_blocks, declared_exits=declared_exits)


def _gate_runs(run):
    """Group consecutive border cells with the same gate id and colour."""
    out = []
    cur = None
    for pos, gid, col in run:
        if gid == ".":
            cur = None
        elif cur and cur[0] == gid and cur[1] == col and cur[2] + cur[3] == pos:
            cur[3] += 1
        else:
            cur = [gid, col, pos, 1]
            out.append(cur)
    return out


def load_level(path: str) -> Level:
    with open(path, encoding="utf-8") as fh:
        return parse_level(fh.read())


# --------------------------------------------------------------------------
# Cross-check of the grids against the optional BLOCKS / EXITS tables.

COLOR_NAMES = {"Y": "Y", "R": "R", "P": "P", "O": "O", "T": "T",
               "DB": "B", "LB": "b", "DG": "G", "LG": "g", "LP": "p"}

_RA = {
    "RA_TL": {(0, 0), (1, 0), (0, 1)},
    "RA_TR": {(0, 0), (1, 0), (1, 1)},
    "RA_BL": {(0, 0), (0, 1), (1, 1)},
    "RA_BR": {(1, 0), (0, 1), (1, 1)},
}


def _shape_cells(shape: str):
    if shape in _RA:
        return _RA[shape]
    m = re.fullmatch(r"(\d+)x(\d+)(?:_([HV]))?", shape)
    if not m:
        return None
    a, b, orient = int(m.group(1)), int(m.group(2)), m.group(3)
    wd, ht = (b, a) if orient == "V" else (a, b)
    return {(dx, dy) for dx in range(wd) for dy in range(ht)}


def check_against_tables(level: Level) -> list:
    """Return human-readable mismatches between the grids and the helper tables."""
    problems = []
    if level.declared_blocks:
        declared = {row[0]: row for row in level.declared_blocks}
        if set(declared) != set(level.index):
            problems.append(f"block ids differ: grids={sorted(level.index)} "
                            f"table={sorted(declared)}")
        for bid, row in declared.items():
            if bid not in level.index:
                continue
            b = level.blocks[level.index[bid]]
            if COLOR_NAMES.get(row[1], row[1]) != b.color:
                problems.append(f"block {bid}: colour {row[1]} vs grid {b.color}")
            if set(b.cells) != _shape_cells(row[2]):
                problems.append(f"block {bid}: shape {row[2]} vs grid {sorted(b.cells)}")
            extras = row[3:]
            axis = {"ar=h": "h", "ar=v": "v"}
            want_axis = next((axis[e] for e in extras if e in axis), None)
            want_ice = next((int(e[3:]) for e in extras if e.startswith("ic=")), 0)
            if want_axis != b.axis:
                problems.append(f"block {bid}: axis {want_axis} vs grid {b.axis}")
            if want_ice != b.ice:
                problems.append(f"block {bid}: ice {want_ice} vs grid {b.ice}")
    if level.declared_exits:
        got = {(g.id, g.color, g.side, g.start, g.length) for g in level.gates}
        want = set()
        for gid, col, side, x, y, ln in level.declared_exits:
            start = int(x) if side in "tb" else int(y)
            want.add((gid, COLOR_NAMES.get(col, col), side, start, int(ln)))
        if got != want:
            problems.append(f"gates differ: only-in-grid={sorted(got - want)} "
                            f"only-in-table={sorted(want - got)}")
    return problems

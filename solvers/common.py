"""Types shared by the solvers."""
from __future__ import annotations

from dataclasses import dataclass, field

SOLVED, UNSOLVABLE, TIMEOUT = "SOLVED", "UNSOLVABLE", "TIMEOUT"


@dataclass
class SolveResult:
    status: str
    moves: list = field(default_factory=list)   # [(block_id, x, y)] in printed coordinates
    stats: dict = field(default_factory=dict)   # for --verbose and the write-up

    def format(self) -> str:
        lines = [f"STATUS: {self.status}", f"MOVES: {len(self.moves)}"]
        lines += [f"{b} {x} {y}" for b, x, y in self.moves]
        return "\n".join(lines) + "\n"

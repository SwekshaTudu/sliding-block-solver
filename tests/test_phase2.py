"""Tests for the parser, the rules engine and the verifier.

Run from the project folder:  python -m unittest discover -s tests -v
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from level import check_against_tables, load_level, parse_level   # noqa: E402
from rules import (Options, apply_move, can_exit, check_move, from_output,    # noqa: E402
                   generate_moves, initial_state, is_won, to_output)
from verify import verify                                                        # noqa: E402


def lv(n):
    return load_level(os.path.join(ROOT, "levels", f"test{n}.txt"))


def read_level(n):
    with open(os.path.join(ROOT, "levels", f"test{n}.txt"), encoding="utf-8") as fh:
        return fh.read()


SOLVED_1 = "STATUS: SOLVED\nMOVES: 2\n0 0 3\n1 2 0\n"


class ParserTests(unittest.TestCase):
    def test_all_samples_match_their_helper_tables(self):
        for n in range(1, 6):
            with self.subTest(level=n):
                self.assertEqual(check_against_tables(lv(n)), [])

    def test_level1_structure(self):
        L = lv(1)
        self.assertEqual((L.w, L.h), (4, 5))
        b0 = L.blocks[L.index["0"]]
        self.assertEqual((b0.color, b0.x, b0.y, b0.w, b0.h), ("p", 0, 2, 2, 2))
        gates = {(g.id, g.side, g.start, g.length) for g in L.gates}
        self.assertEqual(gates, {("a", "b", 0, 2), ("b", "t", 2, 2)})

    def test_walls_and_modifiers(self):
        L = lv(3)
        self.assertEqual(L.walls, frozenset({(0, 4), (5, 4), (0, 5), (5, 5)}))
        L4 = lv(4)
        self.assertEqual(L4.blocks[L4.index["C"]].ice, 2)
        self.assertEqual(L4.blocks[L4.index["0"]].axis, "h")
        self.assertEqual(lv(5).blocks[lv(5).index["9"]].ice, 1)

    def test_compact_rows_without_spaces_are_accepted(self):
        grids = read_level(1).split("BLOCKS:")[0]
        compact = "\n".join(
            "".join(ln.split()) if ln and ln[0] in ".#abcdefghijklmnopqrstuvwxyz^<>"
            and not ln.startswith(("w=", "h=")) else ln
            for ln in grids.splitlines())
        self.assertNotIn(". . .", compact)           # rows really were compacted
        self.assertEqual(parse_level(compact).blocks, lv(1).blocks)
        self.assertEqual(parse_level(compact).gates, lv(1).gates)

    def test_no_helper_tables_needed(self):
        text = read_level(4).split("BLOCKS:")[0]
        L = parse_level(text)
        self.assertEqual(len(L.blocks), 14)
        self.assertEqual(len(L.gates), 4)


class RulesTests(unittest.TestCase):
    def test_level1_exits(self):
        L = lv(1)
        s = initial_state(L)
        s, left = apply_move(L, s, L.index["0"], 0, 3)
        self.assertEqual(left, ["0"])
        self.assertFalse(is_won(L, s))
        s, left = apply_move(L, s, L.index["1"], 2, 0)
        self.assertEqual(left, ["1"])
        self.assertTrue(is_won(L, s))

    def test_move_generation_level1(self):
        L = lv(1)
        self.assertEqual(len(list(generate_moves(L, initial_state(L)))), 6)

    def test_illegal_moves(self):
        L = lv(1)
        s = initial_state(L)
        i0 = L.index["0"]
        self.assertIn("blocked", check_move(L, s, i0, 1, 2))      # right: hits block 1
        self.assertIn("horizontal or vertical", check_move(L, s, i0, 1, 3))
        self.assertIn("leave the board", check_move(L, s, i0, 0, 4))
        self.assertIn("does not move", check_move(L, s, i0, 0, 2))
        self.assertIsNone(check_move(L, s, i0, 0, 0))            # up 2 is fine

    def test_partial_slide_is_allowed(self):
        L = lv(1)
        s, left = apply_move(L, initial_state(L), L.index["1"], 2, 3)  # down 1 of 2
        self.assertEqual(left, [])

    def test_ice_and_directional(self):
        L4 = lv(4)
        s = initial_state(L4)
        self.assertIn("frozen", check_move(L4, s, L4.index["C"], 1, 1 + 1))
        self.assertIn("horizontally", check_move(L4, s, L4.index["0"], 2, 4))
        L5 = lv(5)
        self.assertIn("frozen", check_move(L5, initial_state(L5), L5.index["9"], 1, 0))

    def test_blocks_on_gates_at_start_level2(self):
        L = lv(2)
        strict = initial_state(L)
        lax = initial_state(L, Options(initial_exit_check=True))
        self.assertEqual(sum(p is None for p in strict.pos), 0)
        gone = sorted(L.blocks[i].id for i, p in enumerate(lax.pos) if p is None)
        self.assertEqual(gone, ["6", "7"])       # the two L-shaped blocks already sit on gates
        self.assertEqual(lax.exited, 2)

    def test_bbox_versus_cells_fit(self):
        text = """ASCII
w=3
h=2
COLOR:
. R . . .
. R . . .
. R R . .
. . . . .
ID:
. a . . .
. 0 . . .
. 0 0 . .
. . . . .
MODIFIERS:
. ^ . . .
. . . . .
. . . . .
. . . . .
"""
        L = parse_level(text)            # L-shaped block flush under a 1-wide gate
        self.assertFalse(can_exit(L, 0, 0, 0, 0, Options(exit_fit="bbox")))
        self.assertTrue(can_exit(L, 0, 0, 0, 0, Options(exit_fit="cells")))

    def test_anchor_option_roundtrip(self):
        L = lv(3)
        i = L.index["6"]                      # RA_BR: first cell is not the bbox corner
        self.assertEqual(Options().anchor, "first_cell")      # the chosen default
        self.assertEqual(L.blocks[i].first_cell, (1, 0))
        x, y = to_output(L, i, 1, 0)                           # bbox (1,0) -> first cell (2,0)
        self.assertEqual((x, y), (2, 0))
        self.assertEqual(from_output(L, i, x, y), (1, 0))
        bbox = Options(anchor="bbox")
        self.assertEqual(to_output(L, i, 1, 0, bbox), (1, 0))
        self.assertEqual(from_output(L, i, 1, 0, bbox), (1, 0))


class ConsistencyTests(unittest.TestCase):
    """generate_moves and check_move are written separately; they must agree."""

    def test_generate_moves_matches_check_move(self):
        for n in range(1, 6):
            L = lv(n)
            s = initial_state(L)
            generated = set(generate_moves(L, s))
            for i in range(len(L.blocks)):
                x, y = s.pos[i]
                candidates = [(i, cx, y) for cx in range(-1, L.w + 1)] + \
                             [(i, x, cy) for cy in range(-1, L.h + 1)]
                for cand in candidates:
                    legal = check_move(L, s, i, cand[1], cand[2]) is None
                    self.assertEqual(legal, cand in generated, (n, cand))

    def test_random_play_keeps_the_board_consistent(self):
        import random
        rng = random.Random(1234)
        for n in range(1, 6):
            L = lv(n)
            for _ in range(60):
                s = initial_state(L)
                for _ in range(80):
                    moves = list(generate_moves(L, s))
                    if not moves:
                        break
                    i, nx, ny = rng.choice(moves)
                    s, _ = apply_move(L, s, i, nx, ny)
                    seen = set()
                    for j, p in enumerate(s.pos):
                        if p is None:
                            continue
                        self.assertFalse(can_exit(L, j, p[0], p[1], s.exited),
                                         "a block that could leave is still on the board")
                        for c in [(p[0] + dx, p[1] + dy) for dx, dy in L.blocks[j].cells]:
                            self.assertTrue(0 <= c[0] < L.w and 0 <= c[1] < L.h)
                            self.assertNotIn(c, L.walls)
                            self.assertNotIn(c, seen)
                            seen.add(c)
                    self.assertEqual(s.exited, sum(p is None for p in s.pos))


class VerifierTests(unittest.TestCase):
    def test_level_with_nothing_to_exit_is_solved_by_zero_moves(self):
        text = """ASCII
w=2
h=1
COLOR:
. . . .
. R R .
. . . .
ID:
. . . .
. 0 0 .
. . . .
MODIFIERS:
. . . .
. . . .
. . . .
"""
        L = parse_level(text)
        self.assertEqual(L.targets, ())
        self.assertTrue(verify(L, "STATUS: SOLVED\nMOVES: 0\n").valid)

    def test_valid_solution(self):
        r = verify(lv(1), SOLVED_1)
        self.assertTrue(r.valid, r.message)

    def test_order_does_not_matter_here(self):
        self.assertTrue(verify(lv(1), "STATUS: SOLVED\nMOVES: 2\n1 2 0\n0 0 3\n").valid)

    def test_rejects_bad_solutions(self):
        L = lv(1)
        cases = {
            "wrong count": "STATUS: SOLVED\nMOVES: 3\n0 0 3\n1 2 0\n",
            "incomplete": "STATUS: SOLVED\nMOVES: 1\n0 0 3\n",
            "illegal slide": "STATUS: SOLVED\nMOVES: 2\n0 1 2\n1 2 0\n",
            "unknown id": "STATUS: SOLVED\nMOVES: 1\nZ 0 0\n",
            "moves a block that already left": "STATUS: SOLVED\nMOVES: 3\n0 0 3\n0 0 2\n1 2 0\n",
            "garbage": "hello",
        }
        for name, text in cases.items():
            with self.subTest(case=name):
                self.assertFalse(verify(L, text).valid)

    def test_unsolvable_and_timeout_are_not_verified(self):
        for status in ("UNSOLVABLE", "TIMEOUT"):
            r = verify(lv(1), f"STATUS: {status}\n")
            self.assertIsNone(r.valid)
            self.assertEqual(r.status, status)

    def test_moving_a_block_that_left_is_rejected(self):
        text = "STATUS: SOLVED\nMOVES: 3\n0 0 3\n1 2 0\n0 0 0\n"
        self.assertFalse(verify(lv(1), text).valid)


if __name__ == "__main__":
    unittest.main()

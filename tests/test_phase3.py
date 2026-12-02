"""Tests for the complete solver (A*) against the slow reference BFS."""
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gen import random_level                      # noqa: E402
from level import load_level, parse_level         # noqa: E402
from rules import Options                         # noqa: E402
from solvers import astar, bfs                    # noqa: E402
from solvers.common import SOLVED, TIMEOUT, UNSOLVABLE   # noqa: E402
from verify import verify                         # noqa: E402


def lv(n):
    return load_level(os.path.join(ROOT, "levels", f"test{n}.txt"))


class SampleLevelTests(unittest.TestCase):
    EXPECTED_LENGTH = {1: 2, 2: 10, 5: 43}     # shortest solutions (slow levels 3, 4 below)

    def test_fast_levels_are_solved_optimally_and_verify(self):
        for n, length in self.EXPECTED_LENGTH.items():
            with self.subTest(level=n):
                L = lv(n)
                r = astar.solve(L, time_limit=60)
                self.assertEqual(r.status, SOLVED)
                self.assertEqual(len(r.moves), length)
                self.assertTrue(verify(L, r.format()).valid)


class RegressionTests(unittest.TestCase):
    PENDING_AT_ROOT = """ASCII
w=4
h=4

COLOR:
. Y Y Y . .
. . Y Y Y .
R . Y Y Y .
R . . . R .
Y . . . . .
. . Y Y Y .

ID:
. b b b . .
. . 0 1 1 .
c . 0 0 1 .
c . . . 2 .
a . . . . .
. . d d d .

MODIFIERS:
. ^ ^ ^ . .
. . . . . .
< . . . . .
< . . . . .
< . . . . .
. . v v v .
"""

    def test_block_already_on_gate_leaves_for_free(self):
        # Block 0 rests on a gate from the start. Without the initial exit check it
        # leaves after any first slide, so the shortest answer is 2 moves, not 3.
        L = parse_level(self.PENDING_AT_ROOT)
        got = astar.solve(L, Options(), time_limit=10)
        self.assertEqual(len(got.moves), 2)
        self.assertEqual(len(bfs.solve(L, Options(), time_limit=10).moves), 2)
        self.assertTrue(verify(L, got.format()).valid)

    def test_initial_exit_check_is_applied_by_the_solver(self):
        L = parse_level(self.PENDING_AT_ROOT)
        opts = Options(initial_exit_check=True)
        got = astar.solve(L, opts, time_limit=10)
        self.assertEqual(len(got.moves), len(bfs.solve(L, opts, time_limit=10).moves))
        self.assertTrue(verify(L, got.format(), opts).valid)


class CrossCheckTests(unittest.TestCase):
    def test_astar_matches_bfs_on_random_small_levels(self):
        rng = random.Random(2024)
        solved = unsolvable = 0
        for k in range(250):
            text = random_level(rng)
            opts = Options(exit_fit=rng.choice(["bbox", "cells"]),
                           initial_exit_check=rng.choice([False, True]),
                           anchor=rng.choice(["bbox", "first_cell"]))
            L = parse_level(text)
            ref = bfs.solve(L, opts, time_limit=2)
            if ref.status == TIMEOUT:
                continue
            got = astar.solve(L, opts, time_limit=20)
            with self.subTest(case=k):
                self.assertEqual(got.status, ref.status, text)
                if got.status == SOLVED:
                    solved += 1
                    self.assertEqual(len(got.moves), len(ref.moves), text)
                    v = verify(L, got.format(), opts)
                    self.assertTrue(v.valid, f"{v.message}\n{text}")
                else:
                    unsolvable += 1
        self.assertGreater(solved, 40)      # the generator must produce real puzzles
        self.assertGreater(unsolvable, 5)   # ... and some impossible ones


if __name__ == "__main__":
    unittest.main()

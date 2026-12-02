"""Tests for the fast solver and the command-line interface.

The slowest sample (level 4, about 10-20 s per solver) only runs when the
environment variable SLOW=1 is set:   SLOW=1 python -m unittest discover -s tests
"""
import os
import random
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gen import random_level                                   # noqa: E402
from level import load_level, parse_level                      # noqa: E402
from rules import Options                                      # noqa: E402
from solvers import astar, bfs, complete, fast                 # noqa: E402
from solvers.common import SOLVED, TIMEOUT, UNSOLVABLE        # noqa: E402
from verify import verify                                      # noqa: E402

SLOW = os.environ.get("SLOW") == "1"


def level_path(n):
    return os.path.join(ROOT, "levels", f"test{n}.txt")


class FastSolverTests(unittest.TestCase):
    def test_samples_are_solved_and_verify(self):
        for n in (1, 2, 3, 5):
            with self.subTest(level=n):
                L = load_level(level_path(n))
                r = fast.solve(L, time_limit=30)
                self.assertEqual(r.status, SOLVED)
                self.assertTrue(verify(L, r.format()).valid)

    @unittest.skipUnless(SLOW, "set SLOW=1 to run the slowest sample")
    def test_level4_both_solvers(self):
        L = load_level(level_path(4))
        for solver in (fast, complete):
            with self.subTest(solver=solver.__name__):
                r = solver.solve(L, time_limit=55)
                self.assertEqual(r.status, SOLVED)
                self.assertTrue(verify(L, r.format()).valid)
                if solver is complete:
                    self.assertEqual(len(r.moves), 49)
                    self.assertTrue(r.stats["optimal"])

    def test_never_shorter_than_optimal_and_agrees_on_solvability(self):
        rng = random.Random(77)
        checked = 0
        for k in range(200):
            text = random_level(rng)
            opts = Options(exit_fit=rng.choice(["bbox", "cells"]),
                           initial_exit_check=rng.choice([False, True]),
                           anchor=rng.choice(["bbox", "first_cell"]))
            L = parse_level(text)
            ref = bfs.solve(L, opts, time_limit=2)
            if ref.status == TIMEOUT:
                continue
            got = fast.solve(L, opts, time_limit=20)
            with self.subTest(case=k):
                self.assertEqual(got.status, ref.status, text)
                if got.status == SOLVED:
                    self.assertGreaterEqual(len(got.moves), len(ref.moves), text)
                    v = verify(L, got.format(), opts)
                    self.assertTrue(v.valid, f"{v.message}\n{text}")
                checked += 1
        self.assertGreater(checked, 100)

    def test_bigger_random_levels_are_valid_or_unsolvable(self):
        rng = random.Random(5)
        solved = 0
        for k in range(30):
            text = random_level(rng, w=rng.randint(6, 9), h=rng.randint(6, 9),
                                n_blocks=rng.randint(6, 12))
            L = parse_level(text)
            r = fast.solve(L, time_limit=10)
            with self.subTest(case=k):
                self.assertIn(r.status, (SOLVED, UNSOLVABLE, TIMEOUT))
                if r.status == SOLVED:
                    solved += 1
                    v = verify(L, r.format())
                    self.assertTrue(v.valid, f"{v.message}\n{text}")
        self.assertGreater(solved, 3)


class CompleteSolverTests(unittest.TestCase):
    def test_matches_reference_bfs_exactly(self):
        rng = random.Random(31)
        checked = 0
        for k in range(150):
            text = random_level(rng)
            opts = Options(exit_fit=rng.choice(["bbox", "cells"]),
                           initial_exit_check=rng.choice([False, True]),
                           anchor=rng.choice(["bbox", "first_cell"]))
            L = parse_level(text)
            ref = bfs.solve(L, opts, time_limit=2)
            if ref.status == TIMEOUT:
                continue
            got = complete.solve(L, opts, time_limit=20)
            with self.subTest(case=k):
                self.assertEqual(got.status, ref.status, text)
                if got.status == SOLVED:
                    self.assertEqual(len(got.moves), len(ref.moves), text)
                    self.assertTrue(got.stats["optimal"])
                    self.assertTrue(verify(L, got.format(), opts).valid)
                checked += 1
        self.assertGreater(checked, 80)

    def test_samples(self):
        for n, length in ((1, 2), (2, 10), (3, 24), (5, 43)):
            with self.subTest(level=n):
                L = load_level(level_path(n))
                r = complete.solve(L, time_limit=40)
                self.assertEqual((r.status, len(r.moves)), (SOLVED, length))
                self.assertTrue(r.stats["optimal"])
                self.assertTrue(verify(L, r.format()).valid)

    def test_out_of_time_still_returns_a_valid_answer(self):
        # A time budget too small for A* to finish: the quick answer is returned.
        L = load_level(level_path(3))
        r = complete.solve(L, time_limit=0.3)
        self.assertEqual(r.status, SOLVED)
        self.assertFalse(r.stats["optimal"])
        self.assertTrue(verify(L, r.format()).valid)


class CommandLineTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, os.path.join(ROOT, "solve.py"), *args],
                              capture_output=True, text=True, timeout=120)

    def test_stdout_is_exactly_the_required_format(self):
        for solver in ("complete", "fast"):
            with self.subTest(solver=solver):
                p = self.run_cli(level_path(1), "--solver", solver)
                self.assertEqual(p.returncode, 0)
                lines = p.stdout.splitlines()
                self.assertEqual(lines[0], "STATUS: SOLVED")
                self.assertEqual(lines[1], "MOVES: 2")
                self.assertEqual(len(lines), 4)
                for ln in lines[2:]:
                    self.assertRegex(ln, r"^\S+ \d+ \d+$")

    def test_verbose_output_goes_to_stderr_only(self):
        quiet = self.run_cli(level_path(2), "--solver", "fast")
        loud = self.run_cli(level_path(2), "--solver", "fast", "--verbose")
        self.assertEqual(quiet.stdout, loud.stdout)
        self.assertEqual(quiet.stderr, "")
        self.assertIn("status=SOLVED", loud.stderr)

    def test_cli_output_passes_the_verifier(self):
        for n in (1, 2, 5):
            for solver in ("complete", "fast"):
                with self.subTest(level=n, solver=solver):
                    p = self.run_cli(level_path(n), "--solver", solver)
                    self.assertTrue(verify(load_level(level_path(n)), p.stdout).valid)

    def test_unsolvable_level(self):
        text = """ASCII
w=3
h=1

COLOR:
. . . . .
. R R . .
. . . . .

ID:
. . . . .
. 0 0 . .
. . . . .

MODIFIERS:
. . . . .
. . . . .
. . . . .
"""
        # no gate at all -> nothing needs to leave -> solved with zero moves
        L = parse_level(text)
        self.assertEqual(astar.solve(L).status, SOLVED)
        # now give the block a gate it is too wide for
        text2 = text.replace("""COLOR:
. . . . .""", """COLOR:
. R . . .""", 1).replace("""ID:
. . . . .""", """ID:
. a . . .""", 1).replace("""MODIFIERS:
. . . . .""", """MODIFIERS:
. ^ . . .""", 1)
        L2 = parse_level(text2)
        for solver in (astar, fast):
            r = solver.solve(L2)
            self.assertEqual(r.status, UNSOLVABLE)
            self.assertEqual(r.format(), "STATUS: UNSOLVABLE\nMOVES: 0\n")

    def test_missing_file_is_reported_on_stderr(self):
        p = self.run_cli("no_such_level.txt")
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(p.stdout, "")
        self.assertIn("error", p.stderr)


if __name__ == "__main__":
    unittest.main()

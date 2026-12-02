# Sliding-block gate puzzle solver

Solvers for a puzzle in which coloured blocks slide around a board until every
block leaves through a gate of its own colour. A level is read from an ASCII
file and the program prints a list of moves that solves it.

Two solvers with different approaches are provided, plus a checker that
replays any answer against the rules.

| Solver | Idea | Strength |
|---|---|---|
| `complete` | A* over the whole level | Decides every level and finds a shortest answer when time allows |
| `fast` | Commits to one exit at a time | Very quick on most levels; answer not always shortest |

A plain optimal A* (`astar`) and a slow reference breadth-first search (`bfs`)
are also available for comparison and testing. See `WRITEUP.md` for the design.

## Requirements

* Python 3.9 or newer (developed and tested on Python 3.14)
* No third-party packages

## Setup

```
pip install -r requirements.txt
```

`requirements.txt` contains no packages, so this command does nothing beyond
confirming that the file is valid.

## Running

```
# solve one level (default solver: complete)
python solve.py levels/test1.txt

# choose a solver
python solve.py levels/test1.txt --solver complete
python solve.py levels/test1.txt --solver fast

# print statistics to stderr (stdout is unchanged)
python solve.py levels/test1.txt --solver fast --verbose
```

Other options:

| Option | Meaning |
|---|---|
| `--solver {complete,fast,astar,bfs}` | Which solver to use (default `complete`) |
| `--verbose` | Statistics and warnings on stderr |
| `--time-limit SECONDS` | Give up with `STATUS: TIMEOUT` after this long (default 55) |
| `--exit-fit {bbox,cells}` | How a block must fit a gate (default `bbox`, see below) |
| `--anchor {bbox,first_cell}` | Which cell the printed `x y` refers to (default `bbox`) |
| `--initial-exit-check` | Also let blocks already on a gate leave before the first move |

### Output

Only the answer is written to stdout:

```
STATUS: SOLVED | UNSOLVABLE | TIMEOUT
MOVES: <N>
<block_id> <x> <y>        (one line per slide, only when SOLVED)
```

Each move line gives the block ID and the new top-left position of that
block's bounding box. `(0, 0)` is the top-left cell, `x` grows to the right and
`y` grows downwards. For `UNSOLVABLE` and `TIMEOUT` the program prints
`MOVES: 0`.

Exit code: `0` normally, `1` after `TIMEOUT`, `2` if the level file cannot be
read.

## Checking an answer

`verify.py` replays a solver's output against the rules and says whether it
really solves the level:

```
python solve.py levels/test2.txt > out.txt
python verify.py levels/test2.txt out.txt

# or in one step; --show draws the board after every move
python solve.py levels/test2.txt | python verify.py levels/test2.txt - --show
```

It prints `VALID` or `INVALID` with the reason. Exit code `0` means valid,
`1` invalid, `2` the status was `UNSOLVABLE` or `TIMEOUT` (nothing to replay).

## Tests

```
python -m unittest discover -s tests
```

This takes about a minute. The slowest sample level (level 4) is skipped unless
you ask for it:

```
SLOW=1 python -m unittest discover -s tests          # Linux / macOS
$env:SLOW=1; python -m unittest discover -s tests    # Windows PowerShell
```

The tests cover the parser, the rules, the verifier, both solvers, the command
line, and a comparison of the solvers against the slow reference search on a
few hundred random small levels.

## Rules as implemented

The assignment text leaves a few details open. These are the interpretations
used, so that any difference from the intended rules is easy to find. Items
marked "option" can be changed from the command line.

1. **Gate fit.** A block leaves only if its whole **bounding box** fits inside
   one gate's span and the block is flush against that border. An L-shaped
   block has a 2x2 bounding box, so it needs a gate at least 2 cells wide.
   (option `--exit-fit cells` uses only the cells that touch the border)
2. **Printed position.** `x y` is the top-left corner of the block's bounding
   box. For an L-shape whose top-left box cell is empty this is not a cell of
   the block itself. (option `--anchor first_cell`)
3. **When exits happen.** Exits are checked only after a move. A block that
   already rests on a gate at the start leaves after the first move.
   (option `--initial-exit-check` checks before the first move)
4. **Several exits at once.** After a move, blocks keep leaving until none can,
   because a departure can unlock an ice block.
5. **Reaching a gate sideways.** A block that slides along the border into a
   gate's span also leaves.
6. **Ice.** An `iN` block can neither move nor leave until at least N other
   blocks have left. Any departure counts.
7. **Directional blocks.** `-` slides horizontally only, `|` vertically only.
8. **Blocks without a gate.** A block whose colour has no gate stays on the
   board as an obstacle and does not have to leave.
9. **A slide may stop anywhere** along its line, not only at an obstacle.

## Level files

The format is the one in the assignment: `w=`, `h=`, then the `COLOR:`,
`ID:` and `MODIFIERS:` grids, each `(h+2)` rows by `(w+2)` columns including the
border ring that holds the gates. The `BLOCKS:` and `EXITS:` tables are optional;
if present they are used only to cross-check the grids (mismatches are reported
with `--verbose`). Cells may be separated by spaces or written compactly.
`levels/test1.txt` to `levels/test5.txt` are the five sample levels from the
assignment.

## Project layout

```
solve.py            command-line entry point
level.py            level parser and cross-check against the helper tables
rules.py            readable reference implementation of the rules
engine.py           the same rules compiled to lookup tables for fast search
verify.py           independent checker for solver output
solvers/
  complete.py       A* over the whole level, in two passes
  fast.py           exit-by-exit search
  astar.py          A* (used by complete; also runnable on its own)
  bfs.py            slow reference search used to test the others
  common.py         result type and output formatting
levels/             the five sample levels
tests/              unit tests, random-level generator, solver cross-checks
WRITEUP.md          design write-up
```

## Limitations

* Very jammed levels, where many blocks must be shuffled before the first one
  can leave (level 4 is the hardest sample), take the longest. Level 4 takes
  roughly 10 to 25 seconds per solver on the development machine.
* `complete` proves its answer is shortest only if its second pass finishes in
  time. Otherwise it returns a valid answer from its first pass, which may be a
  move or two longer.
* Searches stop after 3 million stored states, as well as at the time limit, and
  report `TIMEOUT`.

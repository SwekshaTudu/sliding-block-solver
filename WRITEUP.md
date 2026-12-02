# Solver write-up

## Summary

Two solvers with different search strategies share one state representation
and one move generator. `complete` runs A* over the whole level and finds a
shortest solution when time allows. `fast` repeatedly commits to the quickest
way to make one more block leave. Every answer is checked by an independent
replay (`verify.py`). All five sample levels are solved by both solvers in
under 30 seconds on the development machine, and both returned verified answers
on twelve random 12x12 levels with 25 blocks.

## State representation

A block's position is the top-left corner of its bounding box, stored as one
integer `y * W + x`, or `-1` once it has left. A state is the tuple of these
positions. Nothing else is needed:

* the **ice counter** is the number of `-1` entries, so it is derived;
* **walls, gates and block shapes** never change, so they live in tables built
  once per level.

For speed each level is compiled into flat tables: a bitmask of the cells a
block covers at each position, the position reached by sliding one cell in each
direction, whether resting at a position lets the block leave, and the
single-block distance described below. Collision checks are then one integer
`AND` per candidate position.

Blocks with the same colour, shape and modifiers are interchangeable, so the
tuple is kept **canonical**: positions inside each such group are sorted. Swapping
two identical blocks does not create a new state, which matters on levels such as
sample 5 that have many identical 1x1 blocks. Paths are recorded on canonical
states and replayed on the real board at the end to recover real block IDs.

## Move generation

A move slides one active, unfrozen block along an allowed axis, one cell at a
time, until it would hit a wall, the border or another block. **Every** stopping
point along the way is a separate move, because stopping short is often how a
block is lined up with a gate or a cell is freed for another block. A slide
that ends on a matching gate makes the block leave immediately; leaving can
unlock ice blocks, so exits repeat until nothing changes.

**Pruning.** If some slide lets a block leave, only that slide is expanded. This
is safe after the first move: the block has to spend a move to leave anyway, and
removing it can only free space. The first move is excluded, because blocks that
already rest on a gate leave for free after any first slide, so the argument
does not hold there. (A random-level comparison against a plain search caught
exactly this error during development.)

**Lower bound.** For each block, a breadth-first search over its own positions on
an empty board gives the fewest slides it needs to reach a gate. The sum over
remaining blocks never overestimates, because each move moves exactly one block.
It is also consistent. A block that can never reach a gate (gate too narrow,
wrong axis) proves the level unsolvable before any search starts.

## The two solvers

**`complete` — A\* over the whole level, in two passes.**
Pass 1 is weighted A* (estimate counted twice), which finds a good answer
quickly and, since it still visits every reachable state if it must, can also
prove a level `UNSOLVABLE`. Pass 2 is plain A* told to look only for solutions
shorter than the one in hand. If pass 2 finishes, the answer is provably
shortest; if time runs out first, the pass-1 answer is returned. This gives the
guarantee the assignment asks of the first solver (always decides the level)
without ending in a timeout just because optimality is expensive. Plain A*
alone timed out on 3 of 12 random 12x12 levels in a 30-second test; the
two-pass version answered all twelve.

**`fast` — commit to one exit at a time.**
Letting a block leave never turns a solvable position into an unsolvable one:
slides can be undone, and a missing block only frees space and counts towards
ice. So `fast` repeats: search for a short way to make one more block leave,
commit to it, start again. Each search is shallow and steered by the same
distance estimate (weighted). The answer is not always shortest, but the
solver cannot get stuck: if a search runs dry, no block can ever leave again and
the level is unsolvable.

The strategies differ in what they promise. `complete` searches one large space
and can prove optimality; `fast` searches many small ones and trades that proof
for speed.

## Results

Solver time on the development machine (timings vary by a few seconds between
runs). "Exp." is states expanded.

| Level | Size, blocks | `fast`: moves, time | `complete`: moves, time | plain `astar`: moves, time, exp. |
|---|---|---|---|---|
| 1 | 4x5, 2 | 2, <0.01 s | 2, <0.01 s | 2, <0.01 s, 2 |
| 2 | 6x6, 8 | 10, <0.01 s | 10, <0.01 s | 10, <0.01 s, 10 |
| 3 | 6x6, 10 | 27, 0.01 s | 24, 3.5 s | 24, 3.1 s, 58,280 |
| 4 | 6x6, 14 | 49, 15 s | 49, 22 s | 49, 11 s, 257,764 |
| 5 | 3x7, 14 | 43, 0.7 s | 43, 0.8 s | 43, 0.6 s, 16,312 |

* `complete` returned a proven-shortest answer on every sample.
* On level 3, `fast` is far quicker (0.01 s against seconds) but three moves
  longer. This is the intended trade-off.
* **Level 4 is the exception to "fast is fast".** Nothing can leave until a
  22-move shuffle frees the first block, and no cheap estimate sees that, so
  both solvers spend most of their time there. `fast` is no quicker than plain
  A* on this level, and `complete` pays for both passes.
* On twelve random 12x12 levels with 25 blocks, `fast` finished each in at most
  0.5 s. `complete` returned a verified answer for all twelve, and finished the
  shortest-answer proof for most of them within a 30-second test budget; where
  it did not, it returned its pass-1 answer, which was occasionally a move
  longer than `fast`'s.

Estimates that account for blocks standing in the way, and larger weights on
the estimate, were also tried; neither helped on level 4 and the blocker-count
version made it worse, so they were dropped.

## Correctness checks

* `verify.py` replays any output with `rules.py`, a readable implementation
  written separately from the compiled one used in search. It rejects illegal
  slides, moves of frozen or departed blocks, a wrong move count, and runs that
  do not end solved.
* A slow breadth-first search built on `rules.py` is compared with both solvers
  on a few hundred random small levels, with the rule options varied: same
  solvable/unsolvable verdict, `complete` equal in length, `fast` never shorter.
* A separate test checks that move generation in the compiled engine and the
  legality check in `rules.py` agree on every candidate move of all sample
  levels, and random play checks board invariants after every move.
* The sample levels were cross-checked against their own `BLOCKS` and `EXITS`
  tables.

## Assumptions and limitations

Where the assignment is silent, the rules used are listed in the README (gates
need the full bounding box, printed position is the bounding-box top-left, exits
are checked after a move). Each is a single option or constant.

Limits: very jammed levels are the slow case (level 4 is the worst sample);
`complete` proves optimality only when pass 2 finishes in time; the proof of
optimality was checked against an independent search on small levels only, since
no independent search can finish the larger ones; and searches stop at 3 million
stored states to avoid exhausting memory.

# UX-3221: `correlate` prints no command to price its restructuring

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the agent-skills outsider walk, 2026-12-24, main afdd942fc, examples/06 (/mnt/project-files/agent-skills-walk-2026-12-24/) | **Serves:** R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`correlate`'s restructuring block names 18 never-read edges and an 18.0 s saving, but prints no command, and the edges
themselves appear only in `--format json` (`restructuring[0].edges`). Its `Next:` (UX-2903) prices only the top
element. The walker built the `--drop-edge` flags by hand from the JSON (stall, steps 8-12). The block's
sentence does not parse either: `declared build 18 edges among 8 elements were measured never-read`.

## Decomposition

surfaces: `correlate_steps` in `bga/next_steps.py`, the restructuring block in the correlate text
inputs: a restructuring of 1 edge, of many edges, none
journey: R1 checks the biggest saving before acting on it
gap: no runnable step for the restructuring

## Required Fix

When a restructuring is printed, `correlate`'s `Next:` carries `bga whatif RUN --drop-edge A B ...` for its edges (or the text lists the edges), runnable as printed, and the
block's first sentence reads as English.

## Decision

Files: bga/next_steps.py, bga/correlate.py, bga/cli.py, tests/unit/test_every_printed_next_step_runs.py
Guard: `tests/unit/test_every_printed_next_step_runs.py`
Mutation: drop the step; drop one edge from its argv
Model: sonnet, high

- **Cause:** confirmed. `correlate_steps` (`bga/next_steps.py`) reads only `actionable`. The bad sentence is in `format_correlation` (`bga/correlate.py:3718`).
- **Route:** add a step from `restructuring[0]` (already largest first), with id `price-the-restructuring`.
  - argv: `bga whatif RUN --drop-edge P S ...`, every edge. The flag takes two words (`nargs=2`).
  - It leads when its saving exceeds the top row's `potential_saving_us`; otherwise it follows.
  - Reason when whatif will prune: `Those 18 edges priced together: read the "must still be built" line, 10.0 s, the figure above.{where}`
  - Reason otherwise: `Those N edges priced together.{where}`
  - Decide pruning with `edge_whatif.closure`, which needs the graph; `cmd_correlate` has the analyzer.
- **Over 40 edges:** print no step, because a truncated command prices something else. The block says `The N edges are in --format json, under restructuring.`
- **First sentence becomes:** `Restructuring opportunity: 18 declared build edges among 8 elements were never read during the build. They chain those elements along the critical path (18 of the 24 never-read declared edges the per-element lines count):`
- **No step when:** the saving is 0, the projection is null, or attribution is unreliable.
- **Files:** `bga/next_steps.py` (`correlate_steps`), `bga/correlate.py` (`format_correlation`), `bga/cli.py` (`cmd_correlate`). Size ~35. No schema change.
- **Guard:** `TestCorrelate` in `test_every_printed_next_step_runs.py`. The step runs, and its output holds correlate's projected duration. Two existing tests there pin the exact command list and will change.
- **Mutations:** drop the step; drop one edge from argv.
- **Correct in the row:** the syntax is `--drop-edge A B`, not `A:B`. "Projection matches" means the kept line, not the headline 2.0 s.

## Out of Scope

Deciding which edges are safe to drop (judgement; the walk's class c).

## Acceptance Test

On the macro_micro fixture, correlate's printed whatif step runs and its kept-elements line matches the restructuring's; the guard in `test_every_printed_next_step_runs.py` gains the case. Removing the step reddens it.

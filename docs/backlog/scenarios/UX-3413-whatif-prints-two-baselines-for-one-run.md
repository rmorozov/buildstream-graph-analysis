# UX-3413: `whatif` prints two baselines for one capacity-bound run

**Priority:** Low | **Status:** 🔴 Not Started | **Found by:** round 284 (`docs/audits/round-284.md`, "left"), reproduced on main 5baf534a9 | **Serves:** R2, R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`replayed` (`bga/slot_saving.py`) replays the recorded tasks as they are. The edge answer (`bga/edge_whatif.py`) first adds
what a build waits on through runtime edges (`_gated`). Where such an edge binds, one page starts the same build twice. Seven
elements on 2 builders, `e0 -runtime-> e2`, `e1 -runtime-> e2`, `e0 -build-> e5`, `e2 -build-> e6`; seconds 13, 11, 6, 12, 2, 2, 5
(`_capture` of `tests/unit/test_what_an_edge_drop_prints_holds_on_random_graphs.py`, seed 14083):

```text
$ bga whatif RUN --element e3.bst --drop-edge e0.bst e5.bst
  At this run's 2 builders: 26.000s -> 22.000s (saves 4.000s)
  Together: 28.0 s -> 22.0 s (-21.4%), 6.0 s saved.
```

Over seeds 0..19999, 4 of the 1,667 capacity-bound runs with a runtime edge have the two baselines apart. The ungated replay can also
end before the build could: seed 274, `e0 (12 s) -runtime-> e1 (4 s) -build-> e2 (1 s)` on 2 builders, replays at 12 s for a run
of 13 s.

## Decomposition

surfaces: `replayed` and `ranking` in `bga/slot_saving.py`, `_gated` in `bga/edge_whatif.py`
inputs: a runtime edge that binds, one that does not, none; capacity-bound and chain-bound runs; a pull in place of a build
journey: R4 asks for a fix and a dropped edge in one command
gap: a page names two makespans for one unchanged run, and a replay can start a build before what it waits for

## Required Fix

`replayed` and `ranking` replay over the same gated tasks as the edge answer, so every figure on a page starts from one baseline.

## Out of Scope

The replay's order (longest ready build first), which is why a baseline can differ from the observed wall.

## Acceptance Test

On the seven-element run above both lines start from the same figure, and on seed 274 the replay is 13 s; the random-graph guard
checks the `At this run's N builders` baseline too; replaying the recorded tasks without the gating again reddens it.

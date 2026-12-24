# UX-3222: `whatif` and `correlate` disagree on the same never-read edges

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the agent-skills outsider walk, 2026-12-24, main afdd942fc, examples/06 (/mnt/project-files/agent-skills-walk-2026-12-24/) | **Serves:** R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

For the same 18 edges, `correlate` says `finishes in 10.0 s against 28.0 s`, while `whatif` with those 18 `--drop-edge`
says `28.0 s -> 2.0 s (-92.9%)`, `closure: 11 -> 3; pruned 8`: dropping the app's edges prunes the libraries out of
the build. Two commands give the reader two numbers for one change, and neither says why (stall, step 16).

## Decomposition

surfaces: the restructuring replay in correlate, the whatif closure in `bga/whatif`
inputs: edges into the target, edges among libraries, both
journey: R1 prices correlate's proposal with whatif
gap: two models, no statement of the difference

## Required Fix

`correlate`'s restructuring replay and `whatif --drop-edge` agree on the same edges, or whichever keeps the closure says so beside its number.

## Decision

Files: bga/edge_whatif.py, bga/correlate.py, bga/schemas.py, docs/guides/cli.md, tests/unit/test_whatif_prices_an_edge_with_its_elements_kept.py
Guard: `tests/unit/test_whatif_prices_an_edge_with_its_elements_kept.py`
Mutation: pass the pruned graph into the kept replay
Model: sonnet, high

- **Cause:** confirmed. `edge_whatif.project` prunes what leaves the target's closure (`pruned = before_set - after_set`). `correlate.project_without_edges` (`bga/correlate.py:746`), called from `find_restructuring_findings` (`:3079`), prunes nothing.
- **Which is right:** correlate's 10.0 s. "Never read during the build" supports moving an edge to runtime, where the libraries still get built. It does not support shipping without them. 2.0 s answers "what if app did not need the libraries at all".
- **Route:** whatif prints both, taking the second from correlate's own function so the two agree by construction. When `pruned` is non-empty, put this directly under `Replayed makespan`:
  - `  If those 8 elements must still be built (each edge moved to runtime-depends, not deleted): 10.0 s.`
  - Compute it as `project_without_edges(tasks with --element fixes zeroed, run_context, edges)['projected_us']`.
- **correlate's replay line becomes:** `Replaying this run without those edges, every element still built — same durations, same capacity — finishes in 10.0 s against 28.0 s: 18.0 s less`
- **Rejected:**
  - Pruning in correlate: it promises a saving the evidence does not support.
  - A `--to-runtime` flag: more surface for the same number.
- **Files:** `bga/edge_whatif.py`, `bga/correlate.py` (`format_correlation`), `bga/schemas.py`, `docs/guides/cli.md`. Size ~35.
- **Schema:** `whatif/v1` gains optional `edges.projected.kept_elements_us`. It is additive, so no version bump. Text alone cannot do it, because `render` reads the document.
- **Guard:** `tests/unit/test_whatif_prices_an_edge_with_its_elements_kept.py`. On the fixture, correlate's `projected_us` equals `kept_elements_us` for its own edge list, and the line is printed.
- **Mutation:** pass `pruned` into the kept replay.
- **Inputs:** edges into the target (prunes); library-only edges (no prune, no line); both; with `--element`.
- **Limit to record:** whatif's own replay also gates on runtime closures and correlate's tasks do not. The two baselines can therefore differ on graphs with runtime edges. The fixture has only build edges.

## Out of Scope

New edge evidence.

## Acceptance Test

On the macro_micro fixture, correlate's restructuring saving equals whatif's for its own edge list, or the text names the pruned elements. A mutation that restores the disagreement reddens it.

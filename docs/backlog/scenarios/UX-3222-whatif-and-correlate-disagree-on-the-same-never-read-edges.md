# UX-3222: `whatif` and `correlate` disagree on the same never-read edges

**Priority:** Medium | **Status:** 🟢 Done | **Found by:** the agent-skills outsider walk, 2026-12-24, main afdd942fc, examples/06 (/mnt/project-files/agent-skills-walk-2026-12-24/) | **Serves:** R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** test_whatif_prices_an_edge_with_its_elements_kept.py, test_what_an_edge_drop_prints_holds_on_random_graphs.py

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

## Outcome

Gap, base 185e2ed3d, macro_micro, the 18 edges of `correlate`'s restructuring block:

```text
correlate:  Replaying this run with those edges removed — same durations, same capacity — finishes in 19.1 s against 43.2 s: 24.1 s
whatif:     Replayed makespan: 43.2 s -> 3.1 s (-92.7%); observed wall 46.1 s
```

Close, the same two commands:

```text
correlate:  Replaying this run with those edges moved to runtime-depends, every element still built — same durations, same capacity — finishes in 19.1 s against 43.2 s: 24.1 s less
whatif:     Replayed makespan: 43.2 s -> 3.1 s (-92.7%); observed wall 46.1 s
              If those 8 elements must still be built (each edge moved to runtime-depends, not deleted): 19.1 s.
```

| drops | pruned | second line |
|---|---|---|
| the 18 edges | 8 | 19.1 s, `correlate`'s `projected_us` |
| the 18 edges, `--element core.bst` (pruned, and a tail of seven) | 8 | 14.0 s |
| `lib-f.bst app.bst` | 1 | "that element" |
| `core.bst app.bst`, `lib-a.bst lib-b.bst` | 0 | none |
| a successor with a build consumer (three-element run) | 1 | 11.0 s: the consumer still waits for the predecessor |
| `rt.bst` (25 s) a runtime dependency of `core.bst` | 9 | 25.0 s against 49.1 s, in all three commands |
| a dropped runtime edge | any | none |
| a graph without Plane 2 | any | unchanged: the figure reads no Plane 2 |

| mutation | reddened | run |
|---|---|---|
| pruned elements left out of the kept replay | the kept-figure cases | 5 failed, 8 passed |
| runtime-edge check removed | the dropped runtime edge | 1 failed, 12 passed |
| line not printed | the cases that print one | 5 failed, 8 passed |
| `--element` fixes left out of the kept replay | the fixed case | 1 failed, 12 passed |

Deviations: `correlate`'s restructuring replay, and so `analyze`'s `Next:`, waited on build edges alone. It now
runs `whatif`'s gates with each edge moved to runtime-depends (`gated_before_and_after`), so its figures move
wherever a runtime dependency gates, or a build behind the successor waits for the predecessor only through it.
No line is printed for a dropped runtime edge.

After the verifier's hold: a pair another dependency still needs now goes on gating (`q.bst` runtime-depends on
`p.bst`, `s.bst` builds on both: dropping `p -> s` changes nothing), and `correlate`'s block says
`finishes N later` where its replay ends later, not `changes nothing`.

| figure that moved | before | after |
|---|---|---|
| codegen probe, `with it still built` | withheld | 28.1 s, 3.0 s less |
| `rt.bst` run, `correlate` and `analyze` | 25.0 s against 43.2 s | 25.0 s against 49.1 s |
| three-element run, kept line | withheld | 11.0 s |
| 1,202-element synthetic (seed 1), 24 edges | 353.2 s against 351.1 s | 357.6 s against 351.5 s |
| macro_micro, the 18 edges | 19.1 s against 43.2 s | unchanged |

A sweep of 11268 random graphs (2 to 7 elements, 1 to 3 builders) against a replay built apart from
`edge_whatif` ends with no disagreement, `correlate`'s block and `analyze`'s step included; its 400-seed form is
`tests/unit/test_what_an_edge_drop_prints_holds_on_random_graphs.py`. The step is withheld on 64 of 5417 drops
that save: each prunes nothing, so `whatif` prints only the edges deleted, which is another replay there.
The restructuring replay on the synthetic run takes 41-63 ms, from 26-57 ms.

| mutation | reddened |
|---|---|
| the figure not compared, for the step; the baseline not compared | 3 of 159; 2 of 159 |
| later said as nothing | 1 of 13 |
| `correlate()`, `cli.py`, `json.py` or the analyzer drops the dependencies | 1, 2, 1 and 2 of 159 |
| baseline ungated; edges deleted, not moved; still-gated pair removed | 2, 3 and 2 of 159 |
| `--element` fixes left out of the kept replay | 4 of 159 |
| `cli.py` not passing the priced edges | 1 of 128 |

The re-check of the joined head: `_gated` took an element's first pull or build, so behind a missed pull the replay waited for
the pull. `q` 20 s, `p` 1 s, `s` 10 s in a chain, `q -> p` moved, each build after a 1 s missed pull: 20.0 s before, 30.0 s now,
as without pulls. Mutation: pull before build, 1 failed of 15.

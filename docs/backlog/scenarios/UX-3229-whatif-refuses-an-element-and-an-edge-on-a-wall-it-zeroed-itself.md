# UX-3229: `whatif` refuses an element's CPU against a wall it zeroed itself

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the agent-skills outsider walk, 2026-12-24, main afdd942fc, examples/06 (/mnt/project-files/agent-skills-walk-2026-12-24/) | **Serves:** R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_whatif_joins_an_element_and_an_edge.py

## Motivation

`whatif --element core.bst --drop-edge ...` prints two separate results and `Plane 2
cpu_time.per_element['core.bst'].cpu_us is 9591613, more than its 0 ms wall on 4 cores can hold`. Core's wall was
10.0 s in the run; the 0 ms looks like the one `--element` sets, so the plausibility check would be judging the
projection, not the capture (cause to confirm). The message also shows an internal JSON path. The walk could not
price its fixes together (command 17).

## Decomposition

surfaces: `_cpu_plausibility_refusal` in `bga/edge_whatif.py`, the combined `--element` + `--drop-edge` text
inputs: element alone, edge alone, both; a capture whose CPU really is impossible
journey: R1 prices two fixes as one change
gap: a valid capture is called impossible

## Required Fix

The check reads the run's own walls; the combined selection gives one joint result; the refusal names the element in
words, not by its JSON path.

## Decision

Files: bga/edge_whatif.py, bga/schemas.py, tests/unit/test_whatif_joins_an_element_and_an_edge.py
Guard: `tests/unit/test_whatif_joins_an_element_and_an_edge.py`
Mutation: pass the fixed tasks to the refusal; stop skipping fixed heads; drop the Together line; remove the check
Model: sonnet, high

- **Cause:** confirmed. `project` passes `_gated(..., fixed)` tasks, where a fixed build has finish equal to start, into `_bounded`. `_build_walls` then reads 0 ms. On the run's own walls the same check returns no refusal, for both captures.
- **Route, three parts:**
  1. `_bounded` takes the unfixed tasks for the refusal, `_cpu_rates` and `_unattributed_wall`, and the gated tasks for `moved_bound`. `moved_bound` also skips heads in `fixed`; otherwise fixing lib-b and dropping lib-a -> lib-b would report "no CPU rate measured for head lib-b.bst".
  2. With both flags, the last projection line is the joint result: `  Together: 28.0 s -> 18.0 s (-35.7%), 10.0 s saved.` That is the walk's core plus lib-a -> lib-b; the fixture is 43.2 -> 28.1 s.
  3. Refusal wording: `Plane 2 gives core.bst 9.6 s of CPU, more than its 10 ms wall on 4 cores can hold`. Give the two bucket sentences the same treatment. Leave the shape refusals' JSON paths: they describe a malformed file.
- **Files:** `bga/edge_whatif.py`, `bga/schemas.py`. Size ~35.
- **Schema:** additive `edges.projected.unfixed_makespan_us`, present only with `--element`.
- **Guard:** `tests/unit/test_whatif_joins_an_element_and_an_edge.py`. It needs a store-shaped copy of the fixture, because `native_report_beside` requires the parent layout. Update the pin at `test_an_edge_what_if_splits_removed_from_moved_work.py:367`.
- **Mutations:** pass gated tasks to the refusal; stop skipping fixed heads; drop the Together line; remove the plausibility check (the planted impossible `cpu_us` must still be refused).
- **Inputs:** element only, edge only, both, fixed element is the moved head, impossible CPU.

## Out of Scope

The refusal of a capture whose CPU is impossible.

## Acceptance Test

On the macro_micro fixture with Plane 2, core and an edge together project without a refusal, and the text gives one
joint saving; a planted impossible `cpu_us` is still refused. Each mutation reddens its case.

## Outcome

Gap, base 185e2ed3d, macro_micro as a store keeps it, `whatif RUN --element core.bst --drop-edge lib-a.bst lib-b.bst`:

```text
  Replayed makespan with the fixes above: 31.1 s -> 28.1 s (-9.6%); observed wall 46.1 s
  The moved part is unbounded by host capacity: Plane 2 cpu_time.per_element['core.bst'].cpu_us is 16431740, more than its 0 ms wall on 4 cores can hold.
```

Close, same command:

```text
  Replayed makespan with the fixes above: 31.1 s -> 28.1 s (-9.6%); observed wall 46.1 s
  Moved part bounded by spare CPU: at most 3.0 s (-9.6%) on 4 logical cores (physical unknown), head lib-b.bst; ...
  Together: 43.2 s -> 28.1 s (-34.8%), 15.1 s saved.
```

A planted `cpu_us` of 999 s is still refused: `Plane 2 gives core.bst 16.6 min of CPU, more than its 19.1 s wall on 4 cores can hold`.

| mutation | reddened | run |
|---|---|---|
| refusal judged on the gated tasks | joint, fixed head, refusal beside an element | 3 failed, 3 passed |
| fixed heads not skipped | fixed head | 1 failed, 5 passed |
| Together line not printed | joint | 1 failed, 5 passed |
| plausibility check removed | both refusal cases | 2 failed, 4 passed |
| a fixed dependency not read through | fixed head | 1 failed, 5 passed |
| `Together` never says longer | the longer case | 1 failed, 7 passed |
| `Together` silent on pruned elements | both joint cases | 2 failed, 6 passed |

Deviations: a fixed build is also read through when a successor's own move is judged. Skipping the head alone
let its end explain the successor's move, leaving no head and `at most 0 ms` beside 3.0 s moved.
The overflow refusal is now `Plane 2 holds a number too large to be a CPU time`.

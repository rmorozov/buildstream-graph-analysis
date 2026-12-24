# UX-3227: a codegen edge drop is priced at zero on its own

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the agent-skills outsider walk, 2026-12-24, main afdd942fc, examples/06 (/mnt/project-files/agent-skills-walk-2026-12-24/) | **Serves:** R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_zero_edge_drop_names_what_unlocks_it.py

## Motivation

`whatif` with the codegen edges alone says `28.0 s -> 28.0 s`; the only hint is `analyze`'s horizon line, `codegen.bst (build
18.0 s after it, pays off after the step before)`. The same edges are worth 3 s once core.bst is fixed, but no output says
which other change unlocks them, so the reader cannot tell a useless edit from one that pays later (stall, step 13).

## Decomposition

surfaces: the whatif horizon line and its text
inputs: an edge drop that pays alone, one that pays only with another, one that never pays
journey: R1 prices each fix separately
gap: a zero with a coded hint

## Required Fix

When a drop saves nothing alone but does with another selected or proposed change, whatif names that change and the joint saving.

## Decision

Files: bga/edge_whatif.py, bga/schemas.py, tests/unit/test_a_zero_edge_drop_names_what_unlocks_it.py
Guard: `tests/unit/test_a_zero_edge_drop_names_what_unlocks_it.py`
Mutation: drop the line; probe a library instead of the longest element
Model: sonnet, high

- **Cause:** confirmed for the zero. `edge_whatif.render` says nothing when `saving_us == 0`.
- **Route:** only when the saving is 0, one probe. Take the longest critical-path element not already selected (`findings.heaviest_on_path`) and call the existing `project` with it fixed. The data and function are already there; it is one candidate and no search.
  - It pays: `  Alone this saves nothing: core.bst (10.0 s) holds the finish. With core.bst instant too, the same drop takes the build from 21.0 s to 18.0 s, 3.0 s less.`
  - It does not: `  Alone this saves nothing, and nothing more with core.bst, the longest element on the critical path, made instant.`
- **Rejected:** naming the chain, which measures 0 s extra.
- **Files:** `bga/edge_whatif.py` (`answer`, `render`), `bga/schemas.py`. Size ~30.
- **Schema:** additive `edges.projected.unlocked_by` = `{element, before_us, after_us}`, only when the saving is 0.
- **Guard:** `tests/unit/test_a_zero_edge_drop_names_what_unlocks_it.py`. On the fixture, the six codegen edges name core.bst, 31.15 -> 24.15 s.
- **Mutations:** drop the line; probe a library instead of the longest element.
- **Inputs:** pays alone (no line); pays with another; never pays; the longest is already selected (take the next).
- **Correct in the row:** Motivation, Required Fix and Acceptance Test, "the chain" -> "core.bst".

## Out of Scope

Searching all combinations.

## Acceptance Test

On the macro_micro fixture, whatif on the codegen edges alone names core.bst as what unlocks them, with both durations; removing the line reddens it.

## Outcome

Gap, base 185e2ed3d, macro_micro, `whatif RUN` with the six `codegen.bst -> lib-*.bst` edges: the answer is
`Replayed makespan: 43.2 s -> 43.2 s (0.0%)` and nothing names another change.

Close, the same command:

```text
  Alone this saves nothing. With core.bst (19.1 s, the longest on the critical path) instant too, the same drop takes the build from 31.1 s to 24.1 s, 7.0 s less, with codegen.bst no longer built.
```

| case | printed |
|---|---|
| pays alone (`--element core.bst` beside the codegen edges) | no line |
| pays with one more (codegen edges alone) | the line above |
| never pays (`core.bst app.bst`; `toolchain.bst codegen.bst`) | `... With core.bst (19.1 s, the longest on the critical path) instant too, the same drop still saves nothing.` |
| the drop ends later (two builders, five elements) | no line; `21.0 s -> 23.0 s (+9.5%), 2.0 s longer` |
| beside fixes (`--element app.bst`) | `On top of the fixes above the drop saves nothing: ...`, above `Together: ... 3.1 s saved.` |
| the longest already selected | the next longest, `as long as any other on the critical path not already selected` |
| every path element selected | no line, no `unlocked_by` |
| a saving on another line (removed work, or the kept figure) | no line |

| mutation | reddened | run |
|---|---|---|
| line not printed | the five cases that print one | 5 failed, 4 passed |
| the shortest path element probed | the same five | 5 failed, 4 passed |
| printed beside a saving | removed, kept | 2 failed, 7 passed |
| `Alone` kept beside fixes | the fixes case | 1 failed, 8 passed |

Deviations: the probe takes `path_elements_by_duration`, not `heaviest_on_path`, which ranks by saving and so
is not the longest. With `--element` the line opens `On top of the fixes above`, since `Together:` shows a saving
for that selection. `unlocked_by` also carries `element_us`, `standing` and `kept_us`.

After the verifier's hold: `holds the finish` was not measured and is gone, and a drop that ends later was read
as saving nothing. The probe's figure names what is then not built, and gives the kept figure only where
`correlate`'s model agrees: for the codegen edges it does not (28.1 s moved to runtime-depends, 24.1 s for
`correlate`), so no kept figure is printed. `Together:` names the pruned elements too, and is signed.

| mutation | reddened |
|---|---|
| probe without the selection | 2 of 11 |
| standing always `longest`; probe where the drop ends later; unsigned headline | 1 of 11 each |
| probe silent on pruned elements | 2 of 11 |
| kept figure never given; work-lost sentence removed | 1 of 11 each |

The three `whatif` rows together, `RUN` a store copy of macro_micro unless named (`k` the kept line, `T` Together):

| selection | replay | lines |
|---|---|---|
| element alone (`core`) | no edge answer | none of the three |
| edge alone (`lib-a lib-b`) | 43.2 -> 40.2 | no `k`, no `T` |
| both (`core`; `lib-a lib-b`) | 31.1 -> 28.1 | `T` 43.2 -> 28.1 |
| fixed tail, saves 0 (`lib-a`; `lib-a lib-b`) | 40.2 -> 40.2 | `On top of` (never pays), `T` 3.0 s |
| fixed head (`lib-b`; `lib-a lib-b`) | 39.2 -> 36.2 | `T` 7.0 s, moved head `lib-c.bst` |
| fixed and pruned, saves 0 (`lib-f`; `lib-f app`) | 39.2 -> 39.2 | `k` 39.2, `On top of`, `T` |
| prunes, edge alone (`lib-f app`) | 43.2 -> 39.2 | `k` 40.0 |
| fixed head, prunes nothing, saves 0 (`core`; `core app`) | 31.1 -> 31.1 | `On top of`, probing `lib-b.bst`, `T` |
| saves 0, edge alone (`core app`) | 43.2 -> 43.2 | `Alone` (never pays) |
| no Plane 2 | unchanged | same lines; moved part `no Plane 2 report beside this run` |
| impossible `cpu_us` | unchanged | same lines; the refusal in words |
| runtime edge, the runtime dependency dropped | 9.0 -> 4.0, pruned 1 | no `k` |
| runtime edges, a build edge dropped, saves 0 | 9.0 -> 9.0, pruned 1 | no `k`; `Alone` pays with `rt.bst`, 4.0 -> 2.0 |

On the two runtime-edge rows the graph is five elements with `rt.bst` a runtime dependency of `lib.bst`.


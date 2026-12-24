# UX-3414: `blast` and the reach figures count runtime edges as rebuilds

**Priority:** High | **Status:** 🔴 Not Started | **Found by:** the repeat outsider walk, 2026-12-24, main 5baf534a9, examples/06 renamed (/mnt/project-files/agent-skills-walk-2026-12-24-repeat/) | **Serves:** R4, R5 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_blast_is_what_the_cache_keys_say.py`

## Motivation

After the walk moved 24 build edges to runtime, `bga blast engine.bst` still says `Rebuilds 9 elements ... of 11 in this build`, 46.1 s.
`bst show --format '%{name} %{full-key}'` before and after touching a source of `engine.bst`: only `engine.bst` and `all.bst` change.
`answer` in `bga/blast.py` reads `compute_reachability`, which follows every edge. The churn answer already has the right closure,
`compute_rekeyed` (`bga/graph/edg.py`): a key holds the build dependencies and their runtime closure. So the tool hides the second
benefit of the edge fix it advises.

## Decomposition

surfaces: `answer` and `_by_depth` in `bga/blast.py`, `resource_blast` in `bga/cli.py`, `downstream_count` where it is called a rebuild (`bga/diagnostics/analyzer.py`, `bga/findings.py`, `bga/schemas.py`)
inputs: runtime-only consumers, a build edge over a runtime chain, a stack, a junction, a run with no runtime edges
journey: R4 checks what the edge change bought
gap: a rebuild count that the cache keys contradict

## Required Fix

Every surface that says an element's change rebuilds others counts the elements whose cache key it moves; one that means scheduling reach says so.

## Decision

Files: bga/blast.py, bga/cli.py, bga/graph/edg.py, bga/diagnostics/analyzer.py, bga/findings.py, bga/schemas.py, tests/unit/test_a_blast_is_what_the_cache_keys_say.py
Guard: `tests/unit/test_a_blast_is_what_the_cache_keys_say.py`
Mutation: `compute_reachability` back in `answer`; the same in the resource table; the depth tree cut at a runtime-only element
Model: sonnet, high

- **Route:** the rebuilt set is `compute_rekeyed`. The tree walks the full edges but draws only rebuilt elements, each under its nearest rebuilt or touched ancestor, so none is lost behind a runtime-only one.
- List every reader of `downstream_count` and `reachable_downstream` in the Outcome, each as "rebuild" (moved) or "scheduling" (kept).
- **Sweep:** on random graphs with runtime edges, against a key model written in the test (a key hashes the build dependencies' keys and those of their runtime closure).
- A graph with no runtime edges keeps every figure.

## Out of Scope

Early cutoff (`bga cutoff`). Running real bst after a touch (UX-2282).

## Acceptance Test

On the walk's graph `blast engine.bst` rebuilds 2 of 11; over random graphs the set equals the key model's; `compute_reachability` in its place reddens it.

## Outcome

**Gap measured** (base `ddce7e31f`, walk run `20261224T093314Z`: 24 `runtime`, 10 `build` edges):

```text
$ bga blast engine.bst <run>
  Rebuilds 9 elements (8 that build, 1 that assemble) of 11 in this build
  Cost: 46.1 s of build work, measured for 9 of 9
```

**Close measured**, same run:

```text
  Rebuilds 2 elements (1 that build, 1 that assemble) of 11 in this build
  Cost: 12.0 s of build work, measured for 2 of 2
tree: [('engine.bst', 0), ('all.bst', 1)]
```

`bga analyze` on it: `elements.downstream_count` of `engine.bst` 8 -> 1. On `20261224T092707Z`
(no runtime edge) `analyze --diagnostics --format json` differs from the base's in 0 leaves.

Sweep, 55 s, the guard's key model against `answer`, `compute_rekeyed`, `compute_rebuild_reach`
(early cutoff), the tree depths and the resource table's union:

```text
graphs=40082 with_runtime=24131 without_runtime=15951 touched=280908
full_reach_wrong=70652 targets_with_a_consumer_not_rebuilt=57773
shared_resource_pairs=40082 mismatches=0
```

**Readers** of `analyze_graph`'s two keys, and of the reachability behind them:

| reader | meaning |
|---|---|
| diagnostics `compute_blast_radius`: count and weighted duration | rebuild, moved to `rekeyed` |
| same, `is_leaf`; `compute_leaf_analysis` (`downstream_count`) | scheduling, kept |
| `elements.downstream_count` (`bga/analyzer.py`) | rebuild, moved to `rekeyed_count` |
| `reachable_downstream` (only reader was `compute_blast_radius`) | removed, `rekeyed` replaces it |
| `blast.answer`, `cli` resource table, junction `bump_blast_elements` | rebuild, moved |
| `elements.blast_radius` readers: findings, headline, text, correlate, page, timeline | rebuild, moved by the data |
| `serialization_points` "waiting behind it", choke points "Waiting on it" | scheduling, kept |
| `batching` independence, `fan_in` upstream, the page's `downstream:X` filter | scheduling, kept |

Early cutoff and churn already counted keys; `compare` counts nothing from the graph, and its
blast step runs `bga blast`.

**Mutations**, against `tests/unit/test_a_blast_is_what_the_cache_keys_say.py` (5 tests):

| mutation | red |
|---|---|
| `compute_reachability` back in `answer` | 3 failed |
| the same in the resource table | 1 failed |
| depth tree cut at a runtime-only element | 2 failed |
| the same in `analyze_graph`'s `rekeyed` | 1 failed |
| `elements.downstream_count` back to scheduling reach | 1 failed |
| junction bump over every edge | 1 failed |
| `is_leaf` from the rebuilt count | 1 failed (green until `data.bst` joined the fixture) |

Reverted: 5 passed.

**Deviation:** `bga/analyzer.py`, `bga/junction_rollup.py`, `bga/sources.py`, `bga/report/text.py`,
spec 32.7.6 and the fixing guide's quoted Part 32 range were not declared; `bga/findings.py` was declared and needed no edit. Spec Part 25
still says reverse reachability: it is read-only, so 32.7.6 records the reading.

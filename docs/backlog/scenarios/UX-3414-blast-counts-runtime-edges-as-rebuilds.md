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

On `20261224T092707Z` (no runtime edge) `analyze --diagnostics --format json` adds `rebuild_count`
and rewords the reach title and graph shape; no count differs from the base's.

Sweep, 55 s, the guard's key model against `answer`, `compute_rekeyed`, `compute_rebuild_reach`
(early cutoff), the tree depths and the resource table's union:

```text
graphs=40082 with_runtime=24131 without_runtime=15951 touched=280908
full_reach_wrong=70652 targets_with_a_consumer_not_rebuilt=57773
shared_resource_pairs=40082 mismatches=0
```

**Two numbers**, after the verifier's holds. "Rebuilds N" is keys moved, "downstream" is what
waits. `rebuild_count` is new, in `elements` and in each `blast_radius` row; `downstream_count` keeps
`ddce7e31f`'s value, so JSON consumers keep what they had. On the walk run `engine.bst` reads 8 and 1.

| reader | says |
|---|---|
| `bga blast` answer and tree, its resource table, junction `bump_blast_elements` | rebuild |
| `elements.rebuild_count`, row `rebuild_count` and `weighted_duration_us` | rebuild |
| `top_blast_radius`, `blast_radius_ranked_by` (absent when nothing rebuilds; no zero rows) | rebuild |
| finding `blast-radius-reach`, `headline.graph_shape` | rebuild |
| text: the ranking, `Max Blast Radius`; correlate `element_join.blast_radius`, `blast_count` | rebuild |
| page: chapter answer, "Rebuilds if changed", the "Rebuilds" column | rebuild |
| `elements.downstream_count`, row `downstream_count`, `is_leaf`, `risk_score` | scheduling |
| `blast_radius_distribution`, `foundation-candidates`, `top_actions.downstream_count` | scheduling |
| findings ranking (retitled "by downstream reach"), structural, foundation | scheduling |
| page "N downstream", `downstream:X`; timeline args; serialization, choke points, batching | scheduling |

Early cutoff and churn already counted keys; `compare`'s blast step runs `bga blast`.
Where no change rebuilds another, the ranking, reach finding, graph shape and `Max Blast Radius`
are absent and the text and chapter say so once. "measured no durations" needs a run with none.

**Against base** on 600 random graphs, 331 with runtime edges: `downstream_count`, row
`downstream_count`, `risk_score`, `is_leaf`, the distribution and `top_actions` differ on 0.

**Junction walk**, base then head: `compute_by_junction` on 16,000 elements 0.03 s, 0.04 s (first
commit: 79 s); `analyze --diagnostics` on 4,002: 8.5-11.8 s and 97 MB, 9.0-10.2 s and 99-100 MB.

**Mutations**, against `tests/unit/test_a_blast_is_what_the_cache_keys_say.py` (10 tests, 2.6 s):

| mutation | red |
|---|---|
| reachability back in `answer`, the resource table or `rekeyed`; tree cut at a runtime-only one | 1-3 failed |
| a structural element nothing waits on is named | 1 failed |
| zero rows in `top_blast_radius`; `Max Blast Radius: 0`; the "nothing rebuilds" sentence gone | 1-2 failed |
| "measured no durations" on a timed run; a text row says downstream | 1 failed |
| chapter reads `downstream_count`, or loses its zero sentence | 1-2 failed |
| reach finding names `downstream_count`; ranking uses the rebuild order; "1 downstream elements" | 1-2 failed |
| junction bump over every edge; bump builds the closure; weight over all downstream | 1-2 failed |
| `risk_score`, `is_leaf`, either `downstream_count` from the rebuild count | 1-2 failed |

Reverted: 10 passed. A second rebuild filter in the reach finding stayed green, being dead; removed.

**Deviation:** beyond the declared files: `analyzer.py`, `junction_rollup.py`, `sources.py`,
`correlate.py` (it reads a rebuild count), `provenance.py`, `ingest/models.py`, `report/`, four viewer
modules, `bga_timeline.py`, guides, README line count, spec 32.7.6, a Verification Log entry, two golden
JSON files, `quality_reference.json` (12 files grew), and tests that pinned the old wording or fakes;
the report size budgets in `test_the_invariants_hold_for_any_shape.py` (the map and rows add
3,073 B at 52 elements, 9,913 B at 163: 3.6%);
`topologies.blast_radius_disagrees_with_horizon` gained a `tail.bst` so `heavy` is still ranked.
Spec Part 25 still says reverse reachability: it is read-only, so 32.7.6 records the reading.

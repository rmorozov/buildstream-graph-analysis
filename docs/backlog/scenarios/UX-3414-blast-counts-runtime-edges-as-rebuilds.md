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

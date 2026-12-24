# UX-3228: the report denies the CPU accounting it uses

**Priority:** Low | **Status:** 🔴 Not Started | **Found by:** the agent-skills outsider walk, 2026-12-24, main afdd942fc, examples/06 (/mnt/project-files/agent-skills-walk-2026-12-24/) | **Serves:** R1, R5 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_occupancy_block_honesty.py`

## Motivation

One `analyze` text of a two-plane run prints `LB_cpu (CPU over cores): 10.6 s (... coverage 1.00)`, and 30 lines below
it `Dispatch Occupancy (no real CPU accounting in this run)` and `I9 needs real CPU accounting, absent here`
(walk raw `snapshot.txt` 575, 604, 606). The capture measured 42.23 s across 998 of 998 traced processes. The absent
thing is a measured core *capacity* (`effective_cpus_source == "measured"`), which the words do not say.

## Decomposition

surfaces: the occupancy heading and reconciliation line in `bga/report/text.py`
inputs: a two-plane run without measured capacity; a run with neither; a run with measured capacity
journey: R1 reads one report top to bottom
gap: one name for two different measurements

## Required Fix

The heading and the reconciliation line name what is missing (a measured CPU capacity), and do not deny Plane 2's CPU.

## Decision

Files: bga/report/text.py, tests/unit/test_occupancy_block_honesty.py
Guard: `tests/unit/test_occupancy_block_honesty.py`
Mutation: restore either old string
Model: sonnet, high

- **Cause:** confirmed, `bga/report/text.py:1011` and `:1026`.
- **Route:** wording only.
  - `Dispatch Occupancy (task slots, not CPU: this run recorded no measured CPU capacity):`
  - `  Reconciliation: not performed (I9 compares against a measured CPU capacity; this one is inferred)`
  - When capacity is absent (`effective_cpus` is None), end with `; none was recorded)` instead.
- **Files:** `bga/report/text.py`, pins in `tests/unit/test_occupancy_block_honesty.py:70,85`, any guide quoting them. Size ~6. No schema change.
- **Guard:** extend `test_occupancy_block_honesty.py`. Fixture with `--plane2`: `LB_cpu` prints and "no real CPU accounting" does not.
- **Mutation:** restore either old string.

## Out of Scope

Reconciling I9 from Plane 2's CPU.

## Acceptance Test

On a two-plane run without measured capacity, no line says CPU accounting is absent while `LB_cpu` prints; restoring
the old words reddens it.

## Outcome

### Gap, measured

`analyze` of `macro_micro` with Plane 2 at 185e2ed3d printed `LB_cpu (CPU over cores): 17.4 s` and,
below it, `Dispatch Occupancy (no real CPU accounting in this run):` and `Reconciliation: not
performed (I9 needs real CPU accounting, absent here)`.

### Close, measured

```text
  LB_cpu (CPU over cores):     17.4 s (4 cores from host_cpu_count, coverage 0.82)
Dispatch Occupancy (task slots, not CPU: this run recorded no measured CPU capacity):
  Reconciliation: not performed (it compares against a measured CPU capacity; this one is inferred)
```

With no capacity at all the line ends `; none was recorded)`. 7 passed.

### Mutations

| mutation | reddened |
|---|---|
| old heading restored | 2 failed, 5 passed |
| old reconciliation line restored | 3 failed, 4 passed |
| always `this one is inferred` | 1 failed, 6 passed |

### Deviation

The line says `it compares`, not the Decision's `I9 compares`: `I9` is an invariant's internal name.

### Held by the verifier, fixed

With `cpu_budget=8` declared the block printed `source: declared_cpu_budget` and then "this one is
inferred". `bga analyze` on `macro_micro` with `"cpu_budget": 8` in `run-context.json`:

```text
  Capacity: 8.0 (source: declared_cpu_budget)
  Reconciliation: not performed (it compares against a measured CPU capacity; this one is declared)
```

| mutation | reddened |
|---|---|
| a declared budget called "none was recorded" | 1 failed, 7 passed |
| a declared budget called inferred | 1 failed, 7 passed |

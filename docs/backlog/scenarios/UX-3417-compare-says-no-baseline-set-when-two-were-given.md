# UX-3417: `compare` says no baseline set was supplied when two runs were

**Priority:** Low | **Status:** 🔴 Not Started | **Found by:** the repeat outsider walk, 2026-12-24, main 5baf534a9, examples/06 renamed (/mnt/project-files/agent-skills-walk-2026-12-24-repeat/) | **Serves:** R1, R3 | **Topic:** cli | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_short_baseline_set_is_named.py`

## Motivation

`bga compare A B --baseline-run X --baseline-run Y` prints `(no baseline set was supplied, so no measured band was derived)` in its `Why:`, and further
down `No noise band: baseline 2 runs supplied, 3 required` (`out/21` of the walk). `_verdict_rule` (`bga/compare.py`) does not read `baseline_band_shortfall`.

## Decomposition

surfaces: `_verdict_rule` in `bga/compare.py`
inputs: no `--baseline-run`, 1, 2 and 3 of them
journey: R1 adds baselines to get a band
gap: one page states both that a set was given and that it was not

## Required Fix

The reason names the count supplied and the count required.

## Decision

Files: bga/compare.py, tests/unit/test_a_short_baseline_set_is_named.py
Guard: `tests/unit/test_a_short_baseline_set_is_named.py`
Mutation: the shortfall not read
Model: sonnet, high

- **Route:** `_verdict_rule` reads `baseline_band_shortfall`: `2 baseline runs were supplied and a measured band needs 3`.

## Out of Scope

The minimum of three.

## Acceptance Test

With two baselines no line says that none was supplied; ignoring the shortfall reddens it.

## Outcome

Gap measured, `bga compare` on the walk's runs `092707Z` and `092820Z` with two `--baseline-run`s, at `ddce7e31f`:

```text
  Why: ... the fixed 1% band around the baseline (no baseline set was supplied, so no measured band was derived) ...
  No noise band: baseline 2 runs supplied, 3 required
```

Close measured, same command:

```text
  Why: ... the fixed 1% band around the baseline (2 baseline runs were supplied and a measured band needs 3) ...
  No noise band: baseline 2 runs supplied, 3 required
```

Mutation (guard: 4 cases, 0 to 3 baselines, over JSON, text and the CI comment):

| mutation | result |
|---|---|
| the shortfall not read | 2 failed, 2 passed |

Deviation: none.

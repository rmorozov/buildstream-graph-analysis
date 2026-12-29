# UX-4142: a review that builds less fails the efficiency gate

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the rehearsal of `UX-4140`, 2026-12-28 | **Serves:** R4, R6 | **Topic:** guards | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`--fail-on-efficiency-regression` fails a build whose occupancy is some points below its baseline's. `efficiency_regression_exceeds_threshold` calls occupancy "invariant to how much work the build does". On 16 real freedesktop-sdk changes with
nothing slowed (`UX-4140`) it failed 6, exit 5, and all six were faster than their baseline:

```text
6cde2129         4 elements re-keyed   3289.2s -> 286.5s (-91.3%)    IMPROVED
7cd09efe         4                     2033.2s -> 228.3s (-88.8%)
a0b8c904         6                     2033.2s -> 322.3s (-84.2%)
0dfe9dce-again   9                     3289.2s -> 615.1s (-81.3%)    IMPROVED
6a433334        12                     2033.2s -> 589.6s (-71.0%)
9ced9538        25                     1349.2s -> 901.4s (-33.2%)    IMPROVED
```

A review that re-keys four elements in a row has nothing to run beside them. Three of the six were judged by the band, so `UX-4141` leaves them red. The gate already stands aside where a run took stored output for what the other built (`UX-3621`).

## Decomposition

surfaces: `bga/compare.py` (`efficiency_regression_exceeds_threshold`), `bga/cli.py` (the gate's note), `bga/report/ci_comment.py` (the row), `docs/guides/cli.md`, `docs/guides/ci-comment.md`
inputs: the same set built; fewer; more; the same set with one more dependency between two of them
track: judgement: whether the gate stands aside on another set of built elements, or is read against what the graph of that set allows

## Required Fix

The efficiency gate judges only a pair that built the same elements, or judges a build against what its own built set allows. Where it stands aside, the row and stderr say so.

## Out of Scope

The wall-clock gate (`UX-4143`). The floor, `--min-efficiency`.

## Acceptance Test

The six pairs above do not exit 5, and a pair that built one set, with one more dependency that serializes it, still does. Mutation: the set is not asked about.

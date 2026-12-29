# UX-4142: a review that builds less fails the efficiency gate

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the rehearsal of `UX-4140`, 2026-12-28 | **Serves:** R4, R6 | **Topic:** guards | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_review_is_judged_by_its_elements.py`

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

## Decision

```text
Route:     the gate stands aside where what one run alone built, of elements that both graphs hold, is over 1% of its work
Why:       occupancy follows which elements are built: four in a row keep one builder busy, whatever the change did
Rejected:  judging a build against what its own set allows: that is `--fail-on-inefficient-additions` for added elements, and for a review the graph's bound moves with the set
           any difference of the two sets: an element that joined or left the project is the change itself, and it still counts
```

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

## Outcome (round 347, 2026-12-29)

The six pairs, by the replay of `UX-4143` without its flag, so each beside the baseline it had:

```text
            before    after
6cde2129         5        0    not applied: the two runs built different elements
7cd09efe         5        0
a0b8c904         5        0
0dfe9dce-again   5        0
6a433334         5        0
9ced9538         5        0
```

A pair that built one set, one of them with a dependency more that puts two elements in a row, still exits `5`; so does one where the project gained an element.
The row and stderr say `the two runs built different elements, and occupancy follows which ones are built`; `--require-efficiency-signal` makes that exit `7`, as before.

**Mutations:**

```text
the set is not asked about in the row     1 failed   nor in the gate                          2 failed
only what the baseline alone built        1 failed   an element new in the project counts     1 failed
```

**Deviation:** none.

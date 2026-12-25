# UX-3622: a new element taken from a cache is read as built in no time

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-3621 | **Found by:** round 315, 2026-12-25, beside a review's finds | **Serves:** R4 | **Topic:** analysis | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`UX-3621` sets aside an element that one run reused and the other built. One that only one run has was not built by the other, so nothing says what
building it takes. The toy pair of `test_reused_elements_are_not_a_speedup.py`, 180 s, with one element added:

```text
new.bst built, 90 s        180 s to 270 s, gate exit 4
new.bst reused, 1 s        180 s to 181 s, gate exit 0, "only the candidate built new.bst", "1.0 s of work added"
```

With a shared cache another build has often stored it before the review build runs, so the gate judges the change by a lookup.

## Decomposition

surfaces: `bga/reused.py` `block`, `bga/compare.py` `compute_marginal_efficiency`, the text report, the CI comment, the gates' stderr
inputs: an element only in the candidate and one only in the baseline, reused whole or in part; beside elements set aside and alone
gap: the time is unknown and has no bound, so neither the range nor the marginal gate can take it in
track: judgement — whether a gate passes and says so, or refuses

## Required Fix

A comparison names the elements that only one run has and that it reused, says that their build time is in no total, and no gate calls such a
pair a pass without saying so.

## Out of Scope

Estimating the time from an older run of the store.

## Acceptance Test

The pair above: the text, the CI comment and the gate each name `new.bst`, and `--format json` lists it. Mutation: the element left out of the list (red).

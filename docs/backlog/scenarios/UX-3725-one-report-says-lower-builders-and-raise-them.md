# UX-3725: one `bga analyze` report says to lower `--builders` and to raise build concurrency

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the CLI role audit, 2026-12-26; Ruslan asked for the fix the same day | **Serves:** R1, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_ready_work_line_agrees_with_the_builders_recommendation.py`

## Motivation

On the audit's 14-element capture (`payments-image`, 4 builders on 4 cores; `bga analyze .bga/runs/20260307T091500Z`, `415f9cee5`), three places
speak about builders and one contradicts the others:

```text
  3 builders: graph binds — below the 4 configured
    -> Lower --builders to 3.
Builders: 3 with --jobserver off, max-jobs 4 - a small host: 4 cores, ...
  -> 29.30 slot-s of that idle capacity had work ready and waiting for a builder: raising build concurrency is the lever here (`bga sweep` estimates the payoff).
```

The last line (`UX-48`) reads only its own bucket: work was ready while a core slot was free. That is not proof that builders were short. Here the
run had as many builders as cores, so a free slot was a free builder, and the replay gains nothing past 3.

## Decomposition

Input classes: the recommendation supports fewer builders than the run had, the same count, or more; the recommendation is withheld and only the
Builders line speaks; the two disagree; the run is oversubscribed; an element pinned to `-j1`; memory with no room for one more builder; no recommendation at all.
Surfaces: the text report's occupancy block, and the bucket's description in the schema, which said "too few slots to take it", and its label on the page.

## Required Fix

The line keeps its measurement and takes its advice from the report's own builders recommendations. It names more builders only where they do.

## Out of Scope

How the recommendation is computed, and how idle time is split.

## Acceptance Test

`bga analyze` on the capture above prints one direction for builders in all three places (container); the guard holds each input class.

## Outcome (round 323, 2026-12-26)

**Gap measured**: the five of the capture's six runs that print the line (`bga analyze` on each, `415f9cee5`) all said "raising build concurrency
is the lever here". Four of them also said "Lower --builders to 3"; the fifth said that 4 builders, its own count, was right.

**Close measured** (same five runs, this container; the line, cut after "slot-s"):

```text
20260302 ... had work ready, but more builders is not the lever: the capacity recommendation supports 3, and this run had 4.
20260303 ... had work ready, but more builders is not the lever: the capacity recommendation supports 3, and this run had 4.
20260304 ... had work ready, but more builders is not the lever: the capacity recommendation supports 3, and this run had 4.
20260305 ... had work ready, but more builders is not the lever: the capacity recommendation supports 4, and this run had 4.
20260307 ... had work ready, but more builders is not the lever: the capacity recommendation supports 3, and this run had 4.
```

`tests/fixtures/synthetic_multi_subproject`, which has no recommendation, now reads "and nothing here measured whether more builders would take it:
`bga sweep` estimates the payoff." The schema says the same of the bucket, and the
page's label for it, "Idle, too little parallel work", is now "Idle, work ready".

**Mutation table** (`python -m pytest -q -n0` on the guard, 11 tests, each reverted):

| mutation | reddened | count |
|---|---|---|
| the old unconditional advice | the whole report | 1 failed, 10 passed |
| `count <= had` -> `count < had` | the same count | 1 failed, 10 passed |
| only the first reading refuses | one refusal outranks one proposal | 1 failed, 10 passed |
| the Builders line not read | withheld; one refusal outranks one proposal | 2 failed, 9 passed |
| the oversubscribed verdict not read | an oversubscribed run | 1 failed, 10 passed |
| the pinned-element hint not read | a pinned element comes first; memory refuses | 2 failed, 9 passed |
| with no recommendation, builders are the lever | claims nothing | 1 failed, 10 passed |
| the page's old label | the page's label | 1 failed, 10 passed |

**Deviation**: the advice is a new module, `bga/report/ready_work.py`; `text.py` and `_shared.py` are at their size cells. The guard runs the CLI,
so the selector's `max` ceiling goes from 299 to 300 files.

# UX-1433: the artifact contents read pays a project load per 200 elements, and per element after one bad name

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** [the tail audit](../../audits/perf-snapshot-tail-2026-11-29.md), reading `read_artifact_contents` (2026-11-29) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** test_the_contents_read_is_one_call.py

## Motivation

`read_artifact_contents` calls `bst artifact list-contents` once per
`LIST_CONTENTS_CHUNK` (200) build dependencies, and each call loads the
whole project. A 3,335-element project is 17 loads. The chunk exists to
bound the held stdout, not the call. A group that fails is retried one
element at a time, so one unresolvable name costs 200 loads. The audit
cannot run `bst`, so neither cost is measured. The tail's `calls` rows
on Ruslan's project are the reading.

## Decomposition

Input classes: no dependencies, under one chunk, many chunks, one unresolvable name, a junctioned pair sharing a short name. Journey: `bga snapshot` with a project directory, its `calls` rows.

## Required Fix

Read the output as a stream, so the chunk is bounded by argv length, not
by held output. Split a failed group in halves, not into single
elements, which caps one bad name at about 2·log2(group) calls. Keep
`UX-1320`'s rule that no two names in one group share a short spelling.

## Out of Scope

The declared-vs-used computation itself.

## Acceptance Test

The test double in `test_the_contents_read_is_one_call.py`: 3,335
elements are at most 2 calls, and one unresolvable name among 200 costs
at most 16 calls, with the result unchanged.

## Outcome (round 177, 2026-11-29) — 🟢 Done

**Gap measured.** The test double on `de60350c`'s code: 3,335 elements
were 17 calls (`ceil(3335 / 200)`). One unresolvable name among 200 was
201 calls, 1 plus one per element.

**Close measured.** 3,335 elements, the audit's names: 1 call. The
names are 133 KB of argv against the 256 KB budget. One bad name among
200: 17 calls at worst, over every position 0-199, which is
`1 + 2 x ceil(log2 200)`. The output is parsed from the pipe as `bst`
prints it. `test_the_tails_buildstream_calls_are_measured.py` runs it
against a real stub process.

| mutation | reddened |
|---|---|
| the count chunk back at 200 | the 3,335-element clause, 1 failed |
| no argv budget | the budget clause, 1 failed |
| one call per element after a failure | the 17-call clause, 1 failed |
| a lone bad name keeps no key | 1 failed |
| the exit code ignored | 1 failed |
| keep halving when both halves fail | the dense clause, 1 failed |
| the dense rule at any size | the two-missing clause, 1 failed |

**Deviation.** The Acceptance Test said 16 calls for one bad name. Halving
200 takes 8 levels, so the bound is 17. What a project load costs is
still unmeasured; the `calls` rows in a field `tail.json` will show it.

**Review (#355, 2026-11-29).** Bisection doubled the calls when every
name fails (6,669 against 3,352 at 3,335 names). A part whose two halves
both fail now goes one call per name: at most the names plus three per
group, and one bad name among 200 is still at most 17.

**Second review (#355).** Two failed halves only prove each holds a bad
name, so singletons start at 200 names or fewer: two missing names at
the ends of 3,335 bisect again, and all-missing costs 3,406 calls
against the base's 3,352.

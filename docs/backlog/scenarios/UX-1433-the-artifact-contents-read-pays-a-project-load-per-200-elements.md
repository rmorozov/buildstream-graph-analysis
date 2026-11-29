# UX-1433: the artifact contents read pays a project load per 200 elements, and per element after one bad name

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** Ruslan's `tail.json` `calls` rows | **Found by:** [the tail audit](../../audits/perf-snapshot-tail-2026-11-29.md), reading `read_artifact_contents` (2026-11-29) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:his project's `tail.json`

**Guard:** none — not started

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

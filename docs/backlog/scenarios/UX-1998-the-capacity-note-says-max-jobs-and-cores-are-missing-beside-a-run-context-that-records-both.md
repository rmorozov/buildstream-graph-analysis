# UX-1998: the capacity note says max-jobs and cores are missing beside a run-context that records both

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** walk seed 8 (2026-12-07) | **Serves:** R6 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3776; the guard is that row's

## Decomposition

Input classes: run-context with `max_jobs` and measured effective CPUs, without, flag given. Journey: extends walk seed 7's capacity class (`UX-1390`).

## Motivation

`bga analyze inc/run --format text` on `tests/fixtures/same_build_twice_incremental/run` prints "Capacity checks (over/under-subscription,
memory) did not run for this run - missing: the --max-jobs value, a core count (the host or a CPU budget)", while its
`run-context.json` holds `"max_jobs": 1` and `"cpu_accounting": {"effective_cpus": 1}` and the same report prints
"Effective CPUs: 1 (source: measured)". `UX-1390` closed the modelled case; this is the recorded one.

## Required Fix

The capacity checks run on the run-context's recorded values, or the note names why a recorded value does not count.

## Out of Scope

The checks themselves.

## Acceptance Test

On the fixture above the note and the report agree on the max-jobs value and the core count; a mutation that drops the
run-context lookup reddens it.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3776`](UX-3776-a-command-does-not-say-what-the-run-beside-it-holds-or-answers-a-mistake-with-silence.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): `bga analyze tests/fixtures/same_build_twice_incremental/run`; run-context holds max_jobs 1, effective_cpus 1.

```text
55: ... Capacity checks ... did not run for this run — missing: the --max-jobs value, a core count (the host or a CPU budget).
71:  Effective CPUs: 1 (source: measured)
```

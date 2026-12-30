# UX-4464: an element that ran or queued for a core all along is called "waiting, not computing"

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-4460`'s build of 389 freedesktop-sdk elements, 2026-12-30 | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`bga correlate` on `the-rest` of round 360: "components/bison.bst ... runs at only 0.51 cores busy of 4 logical / 2 physical — it is waiting, not computing: look at how it is built before what it builds". The same capture says of its 367 s:

```text
cpu_us 188 s   kernel_cpu_us 263 s   runq_us 133 s   cpu_contended_s 342 of 360 s sampled
(263 + 133) / 367 = 1.08 processes ran or queued for a core, on average
```

It was one serial chain of processes on a full host. The core-wait step needs `runq_us` at or above `cpu_us`, and `UX-4161`'s rule reads `cpu_us` alone, so an element between the two falls to "waiting".

## Decomposition

surfaces: `bga/correlate.py` (`on_one_core`, `_idle_or_serial`), `bga/findings.py`
inputs: run-queue wait under the CPU's; a true sleeper on a full host; a wide element that queues; a capture without `runq_us`
track: judgement: which of `cpu_us`, `kernel_cpu_us` and `runq_us` says that an element was runnable

## Required Fix

An element of which about one process ran or queued for a core all along is not called waiting, in both reports.

## Out of Scope

Splitting the wait per process. Declined: `binary_cost` has it, because `UX-2283` put it there.

## Acceptance Test

A report with bison's figures reads serial on a full host, and one that sleeps for the same time still reads waiting. Mutation: `runq_us` left out.

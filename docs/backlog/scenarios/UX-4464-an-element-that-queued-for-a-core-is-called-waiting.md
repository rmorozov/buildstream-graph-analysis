# UX-4464: an element that ran or queued for a core all along is called "waiting, not computing"

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-4460`'s build of 389 freedesktop-sdk elements, 2026-12-30 | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_an_element_that_holds_one_core_is_not_called_waiting.py`

**Raises:** `bga/correlate.py`, `bga/findings.py`, `bga/plane2.py`, `bga/schemas.py`: the queue and the kernel's count, and what the reports say of them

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

## Decision

```text
Route:     two figures. What an element ran is the kernel's count where the report has one and it is the larger, else `cpu_us`: `cores_busy` and
           `cpu_us` of the join read it, so a shell's forks and a static program count in an old capture too. What it was ready to run is
           that and `runq_us`, where that is known (`queue_is_known`), over its span: from 0.8 on it is not called waiting. The queue counts only where half of the element's CPU samples saw a
           full host, or none were taken
Rejected:  `runq_us` added to `cores_busy`: a queue is no work, and the capacity advice reads it
           a lower line for the core-wait step: it says "the host was full" of an element that mostly ran
Files:     bga/plane2.py bga/correlate.py bga/findings.py docs/guides/cli.md
           tests/unit/test_an_element_that_holds_one_core_is_not_called_waiting.py
Size:      about 25 lines, 80 of tests
Guard:     the named file: bison's figures in both reports; one that sleeps as long; a queue mostly unmeasured; a capture without `runq_us`
Mutation:  `runq_us` left out; the kernel's count left out; an unknown queue counted
Class:     product
Invariant: none
```

## Attacks

- **Medium**, on the code - three processes that queued at once for 4 s and a sleep of 10 s read as one that queued all along: (8.1 + 4.0) / 14.1 = 0.86 - changed:
  the host's samples must show a full host for half of them. A sleeper beside others that keep the host full still reads so; its own samples do not tell it

## Required Fix

An element of which about one process ran or queued for a core all along is not called waiting, in both reports.

## Out of Scope

Splitting the wait per process. Declined: `binary_cost` has it, because `UX-2283` put it there.

## Acceptance Test

A report with bison's figures reads serial on a full host, and one that sleeps for the same time still reads waiting. Mutation: `runq_us` left out.

## Outcome

`bga analyze --plane2` and `bga correlate --plane2` on the stored capture of round 360's 389 elements, before and after:

```text
                                       main f3c564b37      this row
analyze, called computing serially                  7            13
analyze, called waiting                             6             0
bison in correlate                   0.51 cores, waiting   0.71 cores, computes serially, running or in a wait for a free core
```

`bga analyze` says how many of them read so by the queue: 5 of the 13.

**Mutations**, 6, each red: the advice's cores by `cpu_us` alone; `runq_us` left out, of a group too; the kernel's count left out; an unknown queue counted; the host's samples not asked.

**Deviation:** `cores_busy` and `cpu_us` of `element_join` are now by the kernel's count where that is more, so they also grow in a report of an old
capture. So do the cores that the advice on builders calls busy (`summarize_plane2_capacity`): 3.52 to 3.72 of 4 on that capture, which can change the advice. Nothing in the review gate reads them.

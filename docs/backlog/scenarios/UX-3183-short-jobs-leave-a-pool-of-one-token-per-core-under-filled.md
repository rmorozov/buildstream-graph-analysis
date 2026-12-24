# UX-3183: short jobs leave a pool of one token per core under-filled

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-2007`'s reading, round 282, 2026-12-23 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A shared cache turns most compiles into hits of tens of milliseconds, so this is the build a project with recc has most days.
CodSpeed x64, 8 usable CPUs, `recc` leg, 3 repeats, bga-bench runs 51428157906 (9800 lines) and 51430104467 (1800),
[commands](../../audits/data/round-282-recc/commands.txt) 4 and [the logs' lines](../../audits/data/round-282-recc/codspeed.txt):

```text
arms                      lines  jobserver off s    jobserver auto s   median   CPU s
recc-warm / both-warm      9800  15.70-15.80        16.79-16.80        +6.3%    107 / 105
recc-warm / both-warm      1800   7.06-7.08          7.87-7.96         +12.4%    39 / 39
recc-cold / both-cold      1800   9.73-9.94         10.88-10.96        +11.5%    57 / 57
```

The CPU is the same and the pool is not empty (starved 0.00). At 1800 lines cores are idle for 86-94% of the controller's
ticks, with the pool at its width. Off, two elements of eight jobs put 16 on 8 cores; under the pool 8 jobs run, and a job
that starts processes or waits for casd is less than a core. That cause is a reading of the table, not a measurement.

## Decomposition

surfaces: `tools/jobserver/controller.py` (the ceiling, the underload add), the memory gate
inputs: warm recc; cold recc on small units; one long compile per job; a job that waits on casd
gap: the pool's width is the core count, whatever a job uses of its core
track: judgement

## Required Fix

First split the second: fewer jobs, or something each job pays under the pool (the gate's preload, the token's round trip).
An arm with a fixed pool wider than the cores tells them apart. If it is the first, an architect's Decision on a pool that
goes past the core count while cores are idle and memory allows it, without oversubscribing long compiles.

## Out of Scope

recc's own CPU (about 45 ms a run).

## Acceptance Test

A rerun of the `recc` leg at 1800 lines reads both-warm within 5% of recc-warm, and `heavy`'s auto arm no slower than before
(owner:CodSpeed x64).

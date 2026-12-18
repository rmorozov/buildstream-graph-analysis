# UX-2283: the hook splits each process's wall into CPU, run-queue wait and blocked time

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** Ruslan, 2026-12-18 (the scenario lab thread: "can't we derive something from knowing real traced durations and resource consumption profiles made by bga hook", then "yes, let’s file these rows these as well") | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A real capture says how long each process ran and how much CPU it used (`hook.c:589-631`: utime, stime, nvcsw, nivcsw), but not how long it waited for a CPU. Involuntary switches count preemptions, not their length. `/proc/self/schedstat`'s second field is the exact nanoseconds a task spent waiting on a run queue (on this container a bare `cat /proc/self/schedstat` prints `0 0 1` because the current slice is not yet folded in; a `clock_gettime(CLOCK_THREAD_CPUTIME_ID)` before the read flushes it, and under contention the field read run 694.7 ms, runq 1306.3 ms). With it, wall = CPU + run-queue wait + blocked, per process, so the cost of CPU contention on a real host becomes a measurement on every capture rather than a guess.

## Decomposition

surfaces: tools/native_trace/hook.c (the END line), the Plane 2 reader in bga, docs/design/jobserver-protocol.md or the hook's field table
guards: none yet; the architect names them
gap: contention is not measured on real captures, or not carried into the lab
track: an architect shapes it

## Required Fix

The hook reads `/proc/self/schedstat` at exit through its raw `read_proc` and adds `runq_ns=` and `run_ns=` to END, empty when unread (no CONFIG_SCHED_INFO, a refused read) or when it reads 0 run_ns beside non-zero utime + stime, as this container does. Children's wait is not folded in, for the same reason UX-379 gives for its counts. The reader derives `blocked = wall - cpu - runq` per process and sums it per element, `unmeasured` where the field is absent. A systems row: one Decision with `Proof:`, then the breaker's design pass (UX-1904).

## Out of Scope

Extrapolating a curve past the loads or host class it was measured on; speed claims at scales never run.

## Acceptance Test

A process spinning on 2 CPUs beside 4 spinners reads runq near half its wall; one sleeping reads blocked near its wall; with the read refused, END carries no field and the reader prints unmeasured; the guard goes red under the Decision's mutation.

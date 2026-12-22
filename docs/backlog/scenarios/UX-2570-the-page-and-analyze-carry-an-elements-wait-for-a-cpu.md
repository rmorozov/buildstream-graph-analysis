# UX-2570: the page and analyze carry an element's wait for a CPU

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2283 | **Found by:** UX-2283's close, 2026-12-22: the wait is printed by `bga capture report` alone | **Serves:** R1, R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

UX-2283 measures how long each process was ready to run with no core free, and sums it per element in `plane2.json`
(`cpu_time.per_element.*.runq_us`). `bga/report/json.py` picks `cpu_time`'s fields, so `bga analyze` and the page drop
it. A spinner beside four others on two cores reads `0.33 cores busy` there, which looks like an idle element; the
1.34 s of wait beside its 0.66 s of CPU, which says "starved, run fewer builders", is on neither.

## Decomposition

surfaces: `bga/report/json.py` and `bga/schemas.py` (the element's fields), `bga/correlate.py` (its cores-busy reading), the page's element card
inputs: a capture without the words, an element with some processes unmeasured, a starved element, a blocked one
journey: the capture journey's per-element CPU; extends `UX-2283`
gap: the page cannot tell a starved element from a blocked one, and the capture measured which it is

## Required Fix

The element's row carries its wait, the CPU of the same processes and how many of its processes were measured, and
its low cores-busy reading says starved or blocked from them. Unmeasured is said, never 0.

## Out of Scope

`off_cpu_ns` summed over processes: a pipeline counts one wait per stage (UX-2283, P3-2).

## Acceptance Test

Two captures of one low cores-busy figure, one starved beside spinners and one asleep, read differently on the page
and in `bga analyze`; a capture from an older hook says the wait was not measured.

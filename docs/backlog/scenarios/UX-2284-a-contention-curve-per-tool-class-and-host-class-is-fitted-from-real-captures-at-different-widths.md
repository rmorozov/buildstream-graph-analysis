# UX-2284: a contention curve per tool class and host class is fitted from real captures at different widths

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2283 | **Found by:** Ruslan, 2026-12-18 (the scenario lab thread: "can't we derive something from knowing real traced durations and resource consumption profiles made by bga hook", then "yes, let’s file these rows these as well") | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

One compile unit (same source and flags, which the hook sees in argv) appears in captures taken at different builder or max-jobs widths. Its CPU seconds swell with load (cache, memory bandwidth, SMT) and its run-queue wait grows. The fdsdk walk measured the effect: cmake-stage1 took 25.6 min at builders 1 and 33.7 min at builders 4 on one host class. A linear s(u) is refuted by the Graviton readings (UX-2270, v3.1), so the curve must be measured.

## Decomposition

surfaces: a new fitter beside bga's Plane 2 readers, the captures' host class (UX-1002, UX-1400)
guards: none yet; the architect names them
gap: contention is not measured on real captures, or not carried into the lab
track: an architect shapes it after UX-2283

## Required Fix

Per (tool class: cc1, cc1plus, lto1 wpa, lto1 ltrans, as, ld/lld; host class), fit CPU inflation and run-queue wait against the concurrent load u at each process's start, from units matched by (source key, flags) across two or more captures of one host class. The curve carries its observed u range, its sample count and its host class; it is never evaluated outside that range. Write it as a JSON the lab reads.

## Out of Scope

Extrapolating a curve past the loads or host class it was measured on; speed claims at scales never run.

## Acceptance Test

Two synthetic captures where one unit's utime is 10 s at u 1 and 13 s at u 4 fit an inflation of 1.3 at u 4; a query at u 8 is refused naming the observed range 1-4; a capture of another host class is refused; the guard goes red under the Decision's mutation.

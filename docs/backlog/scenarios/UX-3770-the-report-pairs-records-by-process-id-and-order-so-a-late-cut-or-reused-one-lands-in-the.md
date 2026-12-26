# UX-3770: the report pairs records by process id and order, so a late, cut or reused one lands in the wrong place

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `tracer` · wrong-figure, `tracer` · wrong-element, `tracer` · lost-data

**Guard:** none — open, no guard named yet

## Motivation

The readers join a START, an END, opens and a sandbox by pid and by the order of the lines. A START that is printed late shifts the timeline, opens before a sandbox's first START go to the sandbox before it, and a process that leaves by `_exit`, as lld does, never says what it opened. The hook writes `start=` since `UX-1864`, and only some joins read it.

The lines that wait with it: `dev_lows.py --group tracer wrong-figure`, `dev_lows.py --group tracer wrong-element`, `dev_lows.py --group tracer lost-data`.

## Joined

Closed into this row in round 325; each file keeps its case and its reading.

- [`UX-1687`](UX-1687-a-killed-in-driver-clang-stays-open-and-a-reused-pid-drops-it.md) a killed in-driver clang stays open, and a reused pid's -cc1 child drops it from the count. *Seen again: open driver record matches any later same-pid cc1 child.*

## Decomposition

surfaces: `load_records`, `SubtreeCost`, the opens pass in `tools/bst_native_build_tracer.py`; `tools/native_trace_to_chrome_trace.py`; `tools/native_trace/slot_memory.py`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Required Fix

Every join reads the pid with its start time. A record that cannot be joined is counted and named.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

Each case of the group: the right element, or a count that says how many records were not joined. Mutation: the start time left out of one join.

# UX-3768: the hook refuses a thread's blocks after a jump, or a neighbour's on one storage

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `hook` · lost-data

**Guard:** none — open, no guard named yet

## Motivation

The hook knows its own work by a frame and a storage. A handler that jumps out of a deeper frame, and processes that share one thread-local storage, both look like that work, and their paths are refused. The report counts most of them in `dropped`. No build tool was seen to do either.

The lines that wait with it: `dev_lows.py --group hook lost-data`.

## Joined

Closed into this row in round 325; each file keeps its case and its reading.

- [`UX-3102`](UX-3102-processes-on-one-storage-refuse-each-others-opens.md) processes on one storage refuse each other's opens. *Filed after 2026-12-13, not run again.*
- [`UX-3103`](UX-3103-two-jumps-from-deeper-frames-refuse-a-threads-later-blocks.md) two jumps from deeper frames refuse a thread's later blocks. *Filed after 2026-12-13, not run again.*

## Decomposition

surfaces: `hold_block` and the owner tests in `tools/native_trace/hook.c`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Required Fix

A path is refused only while the same thread of the same process is inside the hook; anything else is written.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

`det.py` modes 1 and 2 and three processes on one storage lose no path. Mutation: the frame compared alone.

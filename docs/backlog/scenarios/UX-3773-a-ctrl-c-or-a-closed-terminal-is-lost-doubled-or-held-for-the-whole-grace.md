# UX-3773: a Ctrl-C or a closed terminal is lost, doubled or held for the whole grace

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `capture` · interrupt

**Guard:** none — open, no guard named yet

## Motivation

A capture that a script runs is stopped by a signal that passes a shell, a shim and BuildStream. dash drops it as it starts a command, `timeout` sends it twice, a closed terminal leaves `bst` asking nobody, and grpc in `bst` can deadlock. The user then waits up to 300 s, or `bst` is told twice and drops its summary. An ordinary build script can meet the first.

The lines that wait with it: `dev_lows.py --group capture interrupt`.

## Joined

Closed into this row in round 325; each file keeps its case and its reading.

- [`UX-2430`](UX-2430-bsts-fetch-threads-deadlock-in-grpc-after-a-ctrl-c-early-in-the-build.md) bst's fetch threads deadlock in grpc after a Ctrl-C early in the build. *Filed after 2026-12-13, not run again.*
- [`UX-2804`](UX-2804-a-ctrl-c-as-a-script-starts-a-step-waits-out-the-grace.md) a Ctrl-C as a script starts a long step waits out the grace. *Filed after 2026-12-13, not run again.*
- [`UX-3520`](UX-3520-a-closed-terminal-holds-a-script-capture-for-the-grace.md) a terminal that closes holds a script's capture for the grace. *Filed after 2026-12-13, not run again.*

## Decomposition

surfaces: `tools/bst_run_wrapped.py`, `tools/capture_owner.py`, `tools/process_tree.py`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Required Fix

After one Ctrl-C or a closed terminal the build ends within seconds of BuildStream's own stop, told once. Where BuildStream itself hangs, the capture says so and does not wait out the grace.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

Each case of the group: the time from the signal to the exit, and one interrupt seen by `bst`. Mutation: the second look at a build that did not hear.

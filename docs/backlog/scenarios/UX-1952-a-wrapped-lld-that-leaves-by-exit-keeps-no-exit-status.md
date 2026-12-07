# UX-1952: a wrapped lld that leaves by _exit keeps no exit status

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the round-210 architect's revision of `UX-1860` after breaker pass 1, 2026-12-06 | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

From `UX-1860`'s revision the hook's END closes a record but carries no status (status only from a reaper's waitid
or the spine). lld leaves by `_exit`, so its own END closes the record before `bga-token`'s reap END, which is then
dropped: the link that read `exit_status "0"` on the base reads none. Holding a closed record open for a later
reap END breaks `stream_records`' memory bound, so it was not done there.

## Decomposition

surfaces: `stream_records` in `tools/bst_native_build_tracer.py`
guards: a reap END after the own END for one pid and start; one with none; memory held per record
track: judgement - a bounded look-behind keyed on (pid, start), or a status pass after pairing

## Required Fix

A reap END for the same pid and start as an already-closed record gives that record its status, within a stated bound.

## Out of Scope

The spine's statuses, already exact.

## Acceptance Test

`dtlto.trace`: the link reads `exit_status "0"`. Mutation: the attach removed (None, red).

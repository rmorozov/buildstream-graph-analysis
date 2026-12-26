# UX-1952: a wrapped lld that leaves by _exit keeps no exit status

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the round-210 architect's revision of `UX-1860` after breaker pass 1, 2026-12-06 | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3767; the guard is that row's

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

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3767`](UX-3767-a-command-run-through-our-client-starts-ends-or-is-recorded-otherwise-than-without-it.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): static `bga-token run -- env LD_PRELOAD=hook ld.lld --threads=1 -shared m.o`; --threads=4 keeps the status.

```text
--threads=1: [('/usr/bin/ld.lld --threads=1 -s', None, None)]   (log holds src=reap exit=0)
--threads=4: [('/usr/bin/ld.lld --threads=4 -s', 'reap', '0')]
```

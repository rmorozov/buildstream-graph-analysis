# UX-1552: a reused pid in one sandbox reads closed in the holder tail and open in the holds summary

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1532` | **Found by:** the round-184 breaker pass 2 (suspect S1, ledger rows only) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the repro below is the reproduction, written as a test when the fix lands

## Motivation

Two readers of one ledger disagree on a sandbox key whose pid was reused. `reuse.py` (round-184 scratchpad) writes,
for one sandbox key: acquire 1 (holder SIGKILLed), acquire 1 (pid reused), `closed` tokens 1:

```text
_HolderTail outstanding {}    summarize_jobserver_holds audited 1 open 1
```

`UX-1532` lets the second acquire overwrite the key, and its Q3 mutation reddens if sandbox keys merge. Not
reproduced on a real pid wrap.

## Decomposition

surfaces: `_HolderTail` and `summarize_jobserver_holds` in `tools/jobserver/`
guards: the two readers agree on the reuse sequence
gap: whole-key close vs token-count pairing
track: judgement

## Required Fix

Default taken (reversible, round 184): the `closed` row's token count decides in both readers. It closes holds on
the key oldest first up to its count; a remainder stays open and reads as a leak. `UX-1532`'s Q3 still holds.

## Out of Scope

A real pid wrap inside a sandbox; `UX-1547`'s other-euid holder.

## Acceptance Test

`reuse.py`'s three rows: both readers report one open hold. Mutation: the tail closes the whole key (red).

## Outcome

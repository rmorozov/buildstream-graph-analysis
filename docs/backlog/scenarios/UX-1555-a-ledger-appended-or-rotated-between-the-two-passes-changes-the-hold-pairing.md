# UX-1555: a ledger appended or rotated between the two passes changes the hold pairing

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1524` | **Found by:** the round-184 breaker pass 3 (F3 and a suspect) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the repro below is the reproduction, written as a test when the fix lands

## Motivation

The streaming report reads the ledger twice. `grow3.py` (round-184 scratchpad): acquire pid1 t1, release t2,
acquire pid2 t3, release t4; between the passes, acquire pid1 t0.5 is appended:

```text
peak_holders 2     snapshot before the append 1, after it 1
```

A rotation between the passes reads 2 where either file alone reads 1. Both are older than round 184.

## Decomposition

surfaces: the two-pass hold reduction in `tools/jobserver/ledger.py`
guards: the streaming read equals a full read of one snapshot
gap: the file changing between passes
track: judgement

## Required Fix

Fix the second pass to the first pass's identity and byte length (inode, size), and ignore bytes past it.

## Out of Scope

A ledger written while a single pass reads it.

## Acceptance Test

`grow3.py` and a rotation: `peak_holders` 1. Mutation: the second pass reads to EOF (red).

## Outcome

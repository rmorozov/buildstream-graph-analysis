# UX-1545: the pool does not notice a truncated decisions file, so the broker skips rows written after a truncate

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the round-184 `UX-1524` part A track | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the regrow probe is the reproduction, written as a test when the fix lands

## Motivation

`memory.py` re-checks the file's identity, so a truncate is seen. `pool.py`'s `_complete_rows` does not, and its offset
stays past the new end. Measured with the same probe (`probe184/regrow.py`: 200 rows, truncate, regrow 400 rows past the
old offset, then one tick):

```text
memory.MemoryGate (this tree)   tick2 rows: 400   new rows missing: 0      (run 2026-12-03)
pool, at UX-1524 part A         192 of 400 new rows missing               (round-184 holds record, not rerun)
```

The pool's first tick also reads the whole log into memory.

## Decomposition

surfaces: `_complete_rows` in `tools/jobserver/pool.py`
guards: a truncate followed by a regrow past the old offset loses no row
gap: the pool reader's offset is not checked against the file's identity
track: judgement

## Required Fix

Re-check the decisions file's identity in `_complete_rows` as `memory.py` does, so a truncate resets the offset.

## Out of Scope

`memory.py` (already correct); the whole-log first read, which is a separate bound.

## Acceptance Test

The regrow probe on the pool reads 400 of 400 new rows. Mutation: remove the identity re-check, and the probe reports
missing rows (red).

## Outcome

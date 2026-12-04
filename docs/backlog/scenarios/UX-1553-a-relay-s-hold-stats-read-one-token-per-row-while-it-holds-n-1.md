# UX-1553: a relay's hold stats read one token per row while it holds N-1

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1543`, `UX-1524` | **Found by:** the round-184 breaker pass 2 (suspect S3, read only) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

For a relay, `tokens_held_max` and `p50` read 1 per acquire row and `tokens_series_open` counts 1 for a relay
holding 3, while the width series peaks at N-1 (commit `79caf2d22`). Read from the code, not reproduced.

## Decomposition

surfaces: the plane2/v4 hold reductions in `tools/jobserver/ledger.py`
guards: a `-j4` relay holding 3 reads `tokens_held_max` 3
gap: per-row stats under a holder with several rows
track: judgement

## Required Fix

Sum a holder's open rows before taking per-holder stats, as the width series does.

## Out of Scope

The width series itself (fixed in round 184).

## Acceptance Test

A relay of 4 with 3 parent tokens held: `tokens_held_max` 3, `tokens_series_open` 3. Mutation: per-row stats (red).

## Outcome

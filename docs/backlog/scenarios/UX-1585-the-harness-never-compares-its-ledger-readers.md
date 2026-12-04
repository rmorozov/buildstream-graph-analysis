# UX-1585: the harness never compares its ledger readers

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1552` | **Found by:** the round-185 breaker on `99a3ac233` (`readers.py`), 2026-12-04 | **Serves:** R4 | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

Three readers name the open holds of one ledger: the auditing actor's own `_HolderTail`, a fresh `_HolderTail`,
and `ledger._Pairing` behind `summarize_jobserver_holds`. Round 185 found them disagreeing three times (`UX-1552`
F2, r1 and probe52; `UX-1583`), each by hand. The seeded walk (`tests/jobserver_harness.py`) checks the tokens
and never the readers. The breaker's differential, `readers.py` (round-185 scratchpad `brk185/`, ~30 lines),
runs each seed's walk, then compares the three readers' open sets on its ledger.

The breaker's reasoned suspect, not reproduced: a pid namespace inode freed and reused within one `/proc` scan
could let `_place_blind` skip the withholding it owes a blind process.

## Decomposition

surfaces: `tests/jobserver_harness.py` (lane 6's this round) - a check after each walk
guards: after every walk, the three readers name the same open holds per key
gap: no guard compares the readers, so a disagreement surfaces only in review
track: judgement (which differences are the readers' contract, `UX-1583`'s release order among them)

## Required Fix

`walk` ends with a three-reader check; a disagreement is a `Violation` naming the key and each reader's holds.

## Out of Scope

Fixing a disagreement it finds (each its own row); the namespace-reuse suspect, until reproduced.

## Acceptance Test

`python3 -m tests.jobserver_harness 0 3000` with the check: 0 red, or each red filed. Mutation: `_Pairing` ignores
`of` (`UX-1552` F2b) reddens a seed (red).

## Outcome

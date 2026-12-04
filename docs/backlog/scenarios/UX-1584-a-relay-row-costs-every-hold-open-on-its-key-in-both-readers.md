# UX-1584: a relay row costs every hold open on its key, in both readers

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1552` | **Found by:** the round-185 breaker on `99a3ac233` (`scale.py`, `scale_close.py`), 2026-12-04; Codex on PR 374 (P2, `audit.py:112`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`UX-1552` keeps each one-token relay acquire as a hold. Each row then costs O(H), H the holds open on its key:
`_HolderTail._sync` sums every hold, `holds + [hold]` copies the list, and `_Pairing.take` rebuilds `held[:]`.
The breaker's readings, one adaptive relay holding H one-token holds (round-185 scratchpad `brk185/`):

```text
reader / case                                   before      99a3ac233   (the breaker's baseline)
_HolderTail.refresh, H=2048, 100k rows            0.34 s      6.31 s
summarize_jobserver_holds, H=2048, 100k rows      1.53 s     20.51 s
one `closed` row over 4096 holds (BORROW_MAX)     0.01 s      0.35 s
$ python3 scale.py 2048 100000; python3 scale_close.py 4096    # from a worktree root
```

## Decomposition

surfaces: `_HolderTail._apply`/`_sync` in `tools/jobserver/audit.py`, `_Pairing.take` in `tools/jobserver/ledger.py`
guards: a relay row's cost in each reader, bounded against H
gap: per-row work linear in the holds open on the row's key
track: judgement (a running total per key and an index per element, or relay rows kept as one counted hold)

## Required Fix

A relay row costs each reader O(1) amortized, whatever H; a `closed` row costs O(holds it closes).

## Out of Scope

The non-relay paths, where H is one or two; the readers' agreement (`UX-1552`, `UX-1583`).

## Acceptance Test

`scale.py 2048 100000` within 2x of the baseline reading in both readers, on the same machine. Mutation: `_sync`
sums the list again (red).

## Outcome

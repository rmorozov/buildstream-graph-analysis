# UX-1583: a `release` on a reused key closes the newest hold in the tail and the oldest in the summary

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1552` | **Found by:** the round-185 verifier of `UX-1552` (r2), 2026-12-04 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

A start-less reused key (no `/proc`, or a ledger before protocol version 5): `acquire` 2 (its holder SIGKILLed),
`acquire` 1 on the same pid, `release` 1. `_HolderTail` closes the newest hold (`UX-1532`), `_Pairing` the
oldest (first in, first out), so the readers name different holds open. The same at base 096c0fd03:

```text
$ python3 r2.py <tree>     # round-185 scratchpad p/r2.py
tail    {(5, '', 'h'): ('make', 2, '')}
summary {'make': ('open', 0), 'ninja': ('open', 1)}
```

## Decomposition

surfaces: `_Pairing.take` in `tools/jobserver/ledger.py`, `_HolderTail._apply` in `tools/jobserver/audit.py`
guards: the three readers (the auditing tail, a fresh tail, the summary) name the same holds open after a release
gap: a release pairs by position, newest in one reader, oldest in the other
track: judgement (the tail's rule is the books'; the summary's durations follow it, or the summary keeps FIFO)

## Required Fix

A `release` closes the same hold in both readers on every sequence of one key's rows.

## Out of Scope

A row with `start` (`UX-1534` keys those apart); `closed` and `leaked` rows (`UX-1552`).

## Acceptance Test

r2's three rows, in `tests/unit/`: the tail and the summary name the same hold open. Mutation: the summary pops
the oldest again (red).

## Outcome

# UX-1583: a `release` on a reused key closes the newest hold in the tail and the oldest in the summary

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1552` | **Found by:** the round-185 verifier of `UX-1552` (r2), 2026-12-04 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py`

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

## Outcome (round 195, 2026-12-04) — 🟢 Done

**Premise:** held — the tail closed the newest hold, the summary the oldest, on r2's three rows.

### The gap, measured

```text
# r2.py rebuilt from the Motivation (start-less key (5, '', 'h'): acquire make 2, acquire ninja 1, release 1)
$ python3 r2.py <tree>          # at 02686548f
tail    {(5, '', 'h'): ('make', 2, '')}
summary {'make': ('open', 0), 'ninja': ('open', 1)}
$ python3 -m pytest -n 0 -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py -k newest_hold_in_every_reader
E   assert [{(1, 2)}, {(1, 2)}, {(2, 1)}] == [{(1, 2)}, {(1, 2)}, {(1, 2)}]     # base ledger.py, this test
```

### After

```text
$ python3 r2.py <tree>
tail    {(5, '', 'h'): ('make', 2, '')}
summary {'make': ('open', 1), 'ninja': ('open', 0)}
```

The books' rule decides: `_Pairing.take` closes a `release`'s newest open hold on its key, a relay row's
(`subpool` or `dtlto`, one token a row) as many newest as its tokens cover, at least one - `_HolderTail`'s.
The auditing tail, a fresh tail and `_paired_holds`' end name acquire 1 (2 tokens) open.
`test_a_reused_pid_keeps_both_holds` moves with it: two overlapping holds on one pid read 1 s and 3 s, not
2 s and 2 s (p50 2.0, max 3.0).

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | the summary pops the oldest again (`[0]`, a relay's oldest first) | `test_a_release_on_a_reused_key_closes_the_newest_hold_in_every_reader`; 1 failed, 128 passed |

### Deviation from the Required Fix

The summary's durations follow the tail: a reused pid's overlapping holds pair nested, last in first out.

```text
$ make lint
1235 files already formatted
```

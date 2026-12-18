# UX-1585: the harness never compares its ledger readers

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1552` | **Found by:** the round-185 breaker on `99a3ac233` (`readers.py`), 2026-12-04 | **Serves:** R4 | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py`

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

## Outcome (round 195, 2026-12-04) — 🟢 Done

**Premise:** held — no check compared the three readers; the walk's end now does.

### The gap, measured

```text
$ grep -c "readers_check\|_paired_holds" tests/jobserver_harness.py      # at 02686548f
0
$ python3 -m tests.jobserver_harness 0 400     # the check's first cut, before its contract exclusions
12 red of 400
6 Violation: the readers name key (7, '3009', '', 64)'s open holds apart: {'auditing tail': [], 'fresh tail': [...b.bst 2], 'summary': [...b.bst 2]}
390 Violation: a controller final row: vault 7 + outstanding 4 > ceiling 10
```

### After

`Harness.readers_check`, the walk's last step: the auditing actor's `_HolderTail` (refreshed), a fresh tail and
`_paired_holds`' end name the same open holds per key, each by the acquire row it opened on (the tail's `seq`
and the pairing's index both mapped to the row and its occurrence) with its tokens; a difference is a `Violation`
naming the key and each reader's holds. The readers' contract, excluded exactly:

- order: compared as sets - the summary pairs in `t` order, the tail in file order;
- a zero-token hold: the tail opens one, the summary does not (`_hold_row`);
- a closing row refused or interrupted at its write (UX-1459): its writer's tail closed the holds all the same;
  replayed into the fresh tail before the auditing-vs-fresh comparison, only while that tail has not restarted
  since (seed 6: a refused `closed` row; 454: an interrupt at the append);
- a ledger rotated away at the end: nothing to read.

A restarted tail needs no exclusion: it reads the current file whole, as the fresh one does. Every final row's
`vault + outstanding <= ceiling` (plus the unlanded rows' tokens) is in, kept out by `UX-1586` until it lands (since `UX-1586`'s close: kept out by `UX-1721`, and no final row past the ceiling reads balanced, always):

```text
$ python3 -m tests.jobserver_harness 0 6000 --release UX-1586          # 3 runs of 2000
35 red: 33 `final row: vault + outstanding > ceiling` (UX-1586's class: 25 green under a draft closing a proxied
sandbox's untagged holds at its exit; 1312 checked of the other 8, the same behind a tail restart), 2356, 4808
$ python3 -m tests.jobserver_harness 0 2000; ... 2000 4000; ... 4000 6000
0 red of 2000
1 red of 2000      2356 Violation: books {...} sum to 10, pool 9          (open: UX-1650, red at 02686548f)
1 red of 2000      4808 Violation: _repay refunded 1 for ('E', 'a.bst')   (open: UX-1656, red at 02686548f)
```

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| A1 | `_Pairing` ignores `of` (`if False:`) | `test_the_walks_readers_check_holds_on_a_reused_key[r1-of]`; 1 failed, 1 passed. Seeds 0-5999: none |
| A2 | `_Pairing` releases the oldest (UX-1583 reverted) | `[r2-newest]`; 1 failed, 1 passed. Seeds 0-2099: none |
| A3 | the unlanded rows not replayed into the fresh tail | seeds 6, 18, 454 red |
| A4 | the final-row check let in (`--release UX-1586`) | 33 seeds of 6000 red |

The walk does not reach A1's or A2's shape in 6000 seeds (two holds on one start-less key, the newer closed
first): the check's discriminator for those is the unit test over r1 and r2 written straight to the ledger.

### Deviation from the Required Fix

The final-row half is kept out (`kept_out` `UX-1586`, now `UX-1721`); A1 reddens a unit test, not a seed.

```text
$ make lint
1236 files already formatted
```

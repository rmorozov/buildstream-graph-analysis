# UX-1515: the controller's decisions are not summarized, so an oscillating pool reads as a working one

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** analysis | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_the_controller_decisions_are_summarized.py, tests/unit/test_one_malformed_ledger_row_breaks_no_reader.py

## Motivation

Row 18 of the jobserver scenario doc (2026-12-01), taken by no round. The controller logs each
add and withdraw with its reason, but nothing counts decisions by reason or flags a pool that
grows and shrinks on alternate ticks.

## Decomposition

surfaces: `tools/jobserver/ledger.py`'s decision reader; the report's `jobserver` block
guards: a scripted controller run that oscillates
gap: the oscillation rule - direction changes per minute, or a reversal within N ticks
track: bounded

## Required Fix

Publish decisions by reason and an oscillation count; name the rule in the report.

## Out of Scope

Changing the controller's policy.

## Acceptance Test

A scripted run alternating add and withdraw reports its reversals; a steady run reports 0.
Mutation: count same-direction steps (red).

## Decision

Architect, 2026-12-02.

```text
Route:     the controller row gains `cause` from a closed tuple CONTROLLER_CAUSES (each handler returns action,
           cause, reason; MemoryGate.withhold returns its cause); ledger.py counts rows by (action, cause) and
           reversals = consecutive add/withdraw moves flipping direction within REVERSAL_TICKS = 4 (1 s), the rule's
           text published beside the count in jobserver_pool.decisions
Rejected:  prefix-classifying the free-text reason (it embeds numbers); flips per minute; counting withdraw_held
Files:     tools/jobserver/pool.py (PoolController.tick, _handle_overload, _handle_underload); tools/jobserver/memory.py;
           tools/jobserver/ledger.py; tests/unit/test_the_controller_decisions_are_summarized.py (new)
Guard:     tests/unit/test_the_controller_decisions_are_summarized.py - alternating busy_cores reports reversals > 0,
           a steady climb 0; every row's cause in the tuple
Mutation:  count same-direction steps; count withdraw_held; a cause outside the tuple
Class:     product (R4)
Invariant: none - no token path changes
```

Estimate ~60 production + 80 test lines, sonnet. After UX-1510 (edits PoolController.tick), with UX-1514.

## Outcome

**Gap measured.** Before: a control row had `action` and a free-text `reason` only, and
`jobserver_pool` had no decisions key.

```text
$ git show e441d37b4:tools/jobserver/pool.py | grep -n '"reason": reason' -B8 | grep -E '"(action|cause|reason)"'
921-            "action": action,
922:            "reason": reason,
```

**Close measured.** `PoolController.tick` writes `cause` from `CONTROLLER_CAUSES` (14 values; each
handler returns `(action, cause, reason)`; `MemoryGate.withhold` returns `(cause, reason)`).
`summarize_jobserver_decisions` (ledger.py) fills `jobserver_pool.decisions`:
`by_cause` `[{action, cause, count}]`, `reversals`, and `rule` text. A reversal is an add/withdraw
move against the previous move's direction within `REVERSAL_TICKS` = 4 control rows.
The protocol page gains the `cause` field and a `### Controller causes` table.

```text
$ python3 -m pytest -n 2 -q tests/unit/test_the_controller_decisions_are_summarized.py
9 passed
alternating [low low over]x3 -> reversals 5; steady climb of 6 adds -> 0; flip 5 rows later -> 0
```

`dev_sizes.py --check` (not adopted): `pool.py` file_lines 1709 -> 1731, `ledger.py` 475 -> 504
(with UX-1514: 395 -> 504) and longest_function 56 -> 59, `memory.py` 317 -> 318, `__init__.py` 111 -> 115.

Decision deltas: `MemoryGate.withhold` changes its return from `str` to `(cause, reason)`, so
`test_the_memory_gate_reads_the_cgroup.py` line 109 unpacks it (assertion strengthened: cause
`rss_over`); `REVERSAL_TICKS` and `CONTROLLER_CAUSES` are exported from `tools/jobserver/__init__.py`.

| Mutation | Red |
|---|---|
| count same-direction steps (`!=` to `==`) | 3 failed, 6 passed |
| count `withdraw_held` as a move | 1 failed, 8 passed |
| a cause outside the tuple (`in_band` to `inband`) | 2 failed, 7 passed |
| window `<= REVERSAL_TICKS + 1` | 1 failed, 8 passed |
| `MemoryGate.withhold` cause `rss_gate` | 1 failed, 8 passed |

**Review fixes** (breaker at 0958dbc6c, `dec.py`): a control row with `"cause":7` beside string causes raised
`TypeError` at `sorted`, and one bad row killed `report_block`. A control row is now a string `action` and an int
`pool`, and only a string `cause` is counted; the table and its mutations are UX-1514's review fixes 3.

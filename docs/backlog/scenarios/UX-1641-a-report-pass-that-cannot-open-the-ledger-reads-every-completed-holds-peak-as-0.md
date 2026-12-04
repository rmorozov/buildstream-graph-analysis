# UX-1641: a report pass that cannot open the ledger reads every completed hold's peak as 0

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1640` | **Found by:** the round-191 `UX-1640` harness (the report reader under an EIO at its second open) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** test_each_breaker_find_replays_under_the_harness.py

## Motivation

`summarize_jobserver_holds` reads the ledger in two passes. `iter_jsonl_rows` swallows an `OSError` at open, so a
second pass that meets EIO reads no rows and books `peak_holders` 0. Two holds one after the other (peak 1), then the
report with EIO at its second open:

```text
peak_holders {'make': 0}, each pass's file alone [{'make': 1}, {}]
```

Walk: 11 of seeds 0-999 red with the keep-out released.

## Decomposition

surfaces: `tools/jobserver/ledger.py` (`summarize_jobserver_holds`), `tools/jobserver/_jsonl.py` (`iter_jsonl_rows`)
guards: the `test_1641_*` pin, flipped; the walk's report check with its keep-out released
gap: whether a failed pass reads unknown for the whole report or for the pass's figures only
track: bounded

## Required Fix

A pass that cannot read the ledger leaves the report's verdict unknown and says which pass failed, never a 0.

## Out of Scope

The two passes' disagreement on an appended or rotated ledger (`UX-1555`).

## Acceptance Test

`test_1641_*` in `tests/unit/test_each_breaker_find_replays_under_the_harness.py` flips from its pin to a guard, and
the walk with the keep-out released is green over seeds 0-999.

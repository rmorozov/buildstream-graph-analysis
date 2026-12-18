# UX-1641: a report pass that cannot open the ledger reads every completed hold's peak as 0

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1640` | **Found by:** the round-191 `UX-1640` harness (the report reader under an EIO at its second open) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_an_unreadable_ledger_pass_reads_no_zero_peak.py`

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

## Outcome

**Gap measured.** Two holds one after the other (peak 1), `summarize_jobserver_holds(LedgerRows(path))`, EIO injected
at the second open, then at the second pass's first `pread` (`peak1641.py`, track scratchpad):

```text
096c0fd03   EIO at second open: peak_holders {'make': 0}   opens 2
478c737b7   EIO at second open: peak_holders {'make': 1}   opens 1    (UX-1555's one open closes the open case)
478c737b7   EIO at second pass's read: peak_holders {'make': 0}       (the read case still open)
```

**Close measured.** `LedgerRows.failures` counts each pass a read failed or met a failed open (a missing file is no
failure). Each reduction compares it across its own pass(es) and reads a short pass as unknown, not zero: holds return
no group, `unpaired`/`malformed`/`out_of_order` `None`, `unreadable` naming the pass (`durations`/`peaks`); tokens
`None`/`None`; waits an empty block with `None` counts and `unreadable`; `ledger_reductions` `None` shares with
`unreadable: "reductions"` (pool series `[]`: `bga_timeline` iterates it). A pass over a closed snapshot is a failure;
a live pass never `pread`s the closed fd's number.

```text
$ python3 -m pytest -q tests/unit/test_an_unreadable_ledger_pass_reads_no_zero_peak.py
c9dfd0916: 2 failed, 7 passed (every reduction, open and read)        now: 9 passed
```

| mutation | reddened | count |
|---|---|---|
| a failed `pread` not counted | read on the second pass | 1 failed, 4 passed |
| each pass reopens the path | open after the first | 1 failed, 4 passed |
| a failed open not counted | open fails first, both | 2 failed, 3 passed |
| holds ignore `failures` | the read case, the open cases | 3 failed, 2 passed |
| a missing file counted unreadable | read whole or absent | 1 failed, 4 passed |
| `failures` read after the first `iter()` | none: each pass counts, order moot (equivalent) | 5 passed |
| `ledger_reductions` ignores `failures` | every reduction, open and read | 2 failed, 7 passed |
| waits ignore `failures` | every reduction, open and read | 2 failed, 7 passed |
| tokens ignore `failures` | every reduction, open and read | 2 failed, 7 passed |
| a live pass `pread`s the closed fd | closed snapshot | 1 failed, 8 passed |
| a pass after close not counted | closed snapshot | 1 failed, 8 passed |

**Deviation.** The unknown is the whole holds block, not one pass's figures. The harness pin's flip is the
orchestrator's, at integration.

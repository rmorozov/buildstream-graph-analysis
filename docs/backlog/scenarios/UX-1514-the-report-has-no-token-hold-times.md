# UX-1514: the report has no token hold times per tool and element

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R1, R4 | **Topic:** analysis | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_the_report_has_hold_times_per_tool_and_element.py, tests/unit/test_a_capture_without_the_jobserver_loses_only_its_ledger.py, tests/unit/test_a_holder_that_took_no_token_is_not_unpaired.py, tests/unit/test_one_malformed_ledger_row_breaks_no_reader.py

## Motivation

Row 17 of the jobserver scenario doc (2026-12-01), shaped for round three and taken by no
round. The ledger has every acquire and release with `element`, `inv` and `pidns`, but the
report publishes no hold time, so a tool that sits on tokens is invisible.

## Decomposition

surfaces: `tools/jobserver/ledger.py`; the report's `jobserver` block
guards: a fixture ledger with known holds
gap: none
track: mechanical

## Required Fix

Per tool and per element: hold p50, p95 and max, and the peak number of concurrent holders,
from acquire/release pairs joined on `(pid, inv, pidns)`.

## Out of Scope

A viewer chapter.

## Acceptance Test

A fixture ledger with three known holds reads back their p50, p95, max and peak. Mutation:
join on bare pid (red on the two-namespace case).

## Decision

Architect, 2026-12-02. Premise correction: a sandbox without coreutils writes `t` as 0 (`_common.sh:77`, `date +%s.%N || echo 0`); those holds are untimed, not zero-length.

```text
Route:     ledger.py summarize_jobserver_holds: pair each acquire with the next release on (pid, inv, pidns) in t
           order, FIFO per key; p50/p95/max seconds and peak concurrent holders per tool and per element;
           leaked/closed ends counted apart (an audit tick, an upper bound); t 0 or absent counted `untimed`;
           report_block adds `jobserver_holds`
Rejected:  dict-overwrite pairing (loses a reused pid's hold); closing at element end; computing in bga/correlate
Files:     tools/jobserver/ledger.py; tests/unit/test_the_report_has_hold_times_per_tool_and_element.py (new);
           tests/unit/test_a_capture_without_the_jobserver_loses_only_its_ledger.py (key set)
Guard:     tests/unit/test_the_report_has_hold_times_per_tool_and_element.py - three known holds, two sharing pid 7 in
           two namespaces, one t 0: p50/p95/max/peak, untimed 1
Mutation:  join on bare pid; overwrite per key; count t 0 as a 0 s hold
Class:     product (R1, R4)
Invariant: none - a reader of a closed file
```

Estimate ~70 production + 90 test lines, sonnet. Runs with UX-1515 as one track after UX-1510 merges.

## Outcome

**Gap measured.** `report_block()` writes `jobserver_ledger`, `jobserver_tokens_by_element` and `jobserver_tokens_unmapped` from the ledger, no hold time.

```text
$ git show e441d37b4:tools/jobserver/ledger.py | grep -c jobserver_holds
0
```

**Close measured.** `summarize_jobserver_holds` (ledger.py) pairs acquire with release FIFO on
`(pid, inv, pidns)`; `report_block` adds `jobserver_holds`: `by_tool` and `by_element`, each
`holds, p50_s, p95_s, max_s, peak_holders, untimed, audited`. Fixture: pid 7 in two namespaces
(5 s and 1 s, overlapping), pid 9 with t 0.

```text
$ python3 -m pytest -n 2 -q tests/unit/test_the_report_has_hold_times_per_tool_and_element.py \
    tests/unit/test_a_capture_without_the_jobserver_loses_only_its_ledger.py
8 passed in 1.77s
fixture read back: holds 2, p50_s 3.0, p95_s 5.0, max_s 5.0, peak_holders 2, untimed 1, audited 0
```

`dev_sizes.py --check`: `tools/jobserver/ledger.py` file_lines 395 -> 475, `tools/jobserver/__init__.py`
109 -> 111 (not adopted).

Decision deltas: a zero-token `acquire` is no hold (it holds nothing); `peak_holders` counts release-closed holds only.

| Mutation | Red |
|---|---|
| join on bare pid | 1 failed, 5 passed (three known holds: max 4.0, not 5.0) |
| overwrite per key (`open_holds[key] = [row]`) | 1 failed, 5 passed (reused pid) |
| t 0 counted as a 0 s hold | 1 failed, 5 passed (untimed 0, p50 moved) |
| p95 = max | 1 failed, 5 passed (nearest-rank case) |

**Review fixes.** The verifier held that the longest holds were the ones left out (a hold with no
`release` was in neither seconds nor `audited`, so `max_s` and `p95_s` were understated), that
`in t order` was unguarded, that a clock step dropped a hold silently, and that one bad row raised.

- Per tool and element: `open` and `open_lower_bound_s` (acquire to the ledger's last `t`),
  `audited_lower_bound_s` (acquire to the `leaked`/`closed` row's `t`); `max_s` stays completed holds.
- Top level of `jobserver_holds`: `unpaired` (a `release` with nothing open; its acquire is `open`),
  `malformed` (non-dict row, non-numeric or non-finite `t`, unhashable pid, tool or element: skipped).
- `tokens_by_element` and `_width_series` skip the same rows instead of `float("abc")` raising.

| Review mutation | Red (tests/unit/test_the_report_has_hold_times_per_tool_and_element.py) |
|---|---|
| no `sorted` in `_hold_rows` | 2 failed, 8 passed (out-of-order file, clock step) |
| orphan release not counted | 1 failed, 9 passed |
| open holds not booked | 2 failed, 8 passed |
| `open_lower_bound_s` None | 1 failed, 9 passed |
| `audited_lower_bound_s` None | 1 failed, 9 passed |
| open end 0 not the last `t` | 1 failed, 9 passed |
| `float("abc")` not caught | 1 failed, 9 passed |
| non-finite `t` kept | 1 failed, 9 passed |
| list pid not skipped | 1 failed, 9 passed |
| list tool not skipped | 1 failed, 9 passed |
| dict element not skipped | 1 failed, 9 passed |
| `t` unguarded in `tokens_by_element` and `_width_series` | 1 failed, 9 passed |

**Review fixes 2** (breaker at 0958dbc6c, `t1.sh`): `bga-token` on an empty vault writes `acquire 0`, `release 0`
(the protocol's `tokens` possibly 0); `_hold_rows` skipped the acquire and kept the release: `unpaired 1`.
Both zero rows are skipped now: `unpaired 0`, no hold. Guard `test_a_holder_that_took_no_token_is_not_unpaired.py`:
skip only the zero acquire again (the old line) 4 failed; skip neither 4 failed; restored 4 passed.

**Review fixes 3** (breaker, `tcrash.py`, `dec.py`): `t ""` raised `ValueError` in `_width_series`, a 400-digit `t`
`OverflowError`, `"cause":7` `TypeError`. Every reader in `ledger.py` and `pool._refills_by_cause` now skips such
a row; `_hold_rows` counts a non-int wrapper `tokens` or a non-string tool or element as `malformed`. Guard: 29 bad
rows, each added to one good ledger, every reader and `report_block` unchanged. Pre-fix: 25 failed, 10 passed.

| mutation | reddened | count |
|---|---|---|
| `_seconds` catches `ValueError` only; `_width_series` `float(t)` | t 400 digits; t empty, t 1e308 | 2 failed, 33 passed each |
| `tokens_by_element`: no int `tokens`; int element kept | tokens list/string; element int | 2 / 1 failed |
| decisions: any cause, any action, any pool; ledger summary any pool | cause, action, pool rows | 2 failed, 33 passed each |
| leaks: `OverflowError` uncaught; any repaid cause; `_refills_by_cause` unhashable cause | inf, repaid cause list | 1 failed, 34 passed each |
| rss: no dict check; admission `int(wait_us)`; holds: tokens unchecked, int tool | 4; 3; 1; 1 rows | 4 / 3 / 1 / 1 failed |

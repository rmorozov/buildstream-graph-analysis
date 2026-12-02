# UX-1524: no test runs the pool for hours or past 200,000 ledger rows

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_pool_reads_each_input_once_over_a_long_run.py`, `tests/unit/test_a_long_ledger_reports_in_bounded_memory.py`

## Motivation

The largest ledger read in a guard is 200,000 rows (182 MiB before streaming); the longest pool
run is a test's. A real night build runs hours and many elements.

## Decomposition

surfaces: a synthetic long-run driver; `tools/jobserver/ledger.py`
guards: rows parsed and peak RSS bounded, not wall
gap: none
track: bounded

## Required Fix

A synthetic run of a million ledger rows and 1,000 elements: audit rows parsed per tick and
peak RSS stay bounded, and the final row balances.

## Out of Scope

Real-host walls.

## Acceptance Test

Rows parsed per tick stay constant; peak RSS under a stated bound. Mutation: re-read the
ledger from offset 0 each tick (red).

## Decision

Architect, 2026-12-02. Premise correction: the named mutation (re-read the ledger from 0) already reddens `test_the_leak_audit_reads_each_row_once.py:116` (UX-1459). The unguarded per-tick re-reads are `pool.py:1413` and `pool.py:1639` (`readlines()` each tick); the memory that grows with rows is `report_block` putting the raw ledger into plane2.json (`ledger.py:388`).

```text
Route:     tests/jobserver_longrun.py drives the real Broker and audit on a scripted clock against a writer appending
           1,000,000 rows over 1,000 elements, counting bytes each reader takes per tick; A tails
           Broker._scan_decisions and AdmissionBroker._scan_requests by offset as _HolderTail does; B has report_block
           publish reductions instead of the raw jobserver_ledger list, moving correlate's and the timeline's readers
Rejected:  wall or rows/s bounds; scaling the existing 200k guard; streaming the raw list (plane2.json still holds 1M rows)
Files:     A: tools/jobserver/pool.py; tests/jobserver_longrun.py (new); tests/unit/test_the_pool_reads_each_input_once_over_a_long_run.py (new).
           B: tools/jobserver/ledger.py; bga/correlate.py; tools/bga_timeline.py;
           tests/unit/test_a_capture_without_the_jobserver_loses_only_its_ledger.py; tests/unit/test_a_long_ledger_reports_in_bounded_memory.py (new)
Guard:     A: tests/unit/test_the_pool_reads_each_input_once_over_a_long_run.py - bytes read per tick per reader <= bytes
           appended since the last tick over 1M rows, final balanced; B: tests/unit/test_a_long_ledger_reports_in_bounded_memory.py -
           report_block peak RSS at 1M rows within 1.1x of 10k rows
Mutation:  readlines() from 0 each tick (A); publish the raw list (B)
Class:     product (R4)
Invariant: each appended byte is read once per reader and the final row balances; the seed injects append, truncate
           and half-line faults
```

Open question for Ruslan (B): may plane2.json stop carrying the raw `jobserver_ledger`? Estimate A ~220, B ~200 lines, opus. A after UX-1510; B after UX-1517.

## Outcome

**Part A.** `tests/jobserver_longrun.py` drives the real `Broker`, `AdmissionBroker` and `MemoryGate` on a scripted
clock (faults per tick: append burst, truncate, half-written row). `_scan_decisions`/`_scan_requests` already tailed
(UX-1531); the one whole-file reader left was `MemoryGate._sandboxes` (`readlines()`), now a 64 KiB tail from
`_roots_offset` that starts over, empty, on a new inode, a shorter file or moved last 64 bytes.

```text
$ python3 tests/jobserver_longrun.py 1000000 1000 1000        (72a6d6d18 -> 52a6e0fc7)
sandboxes bytes read  501009282 -> 22007347   max (read - allowed) 3102000 -> 0   peak rss 37396 -> 36180 KiB
$ python3 -m pytest -n 1 -q tests/unit/test_the_pool_reads_each_input_once_over_a_long_run.py
3 failed, 18 passed -> 29 passed
```

| A mutation | reddened | count |
|---|---|---|
| `readlines()` back in `_sandboxes` | `[sandboxes]` x3, the 4 MiB read | 4 failed, 25 passed |
| the reset as `if False:` | regrown, shorter, replaced; the every-tick map x3 | 6 failed, 23 passed |
| advance by `len(chunk)` | `[sandboxes]` x3 | 3 failed, 26 passed |
| drop the inode / last-bytes comparison | replaced / regrown | 1 failed, 28 passed each |
| one `read()`, not 64 KiB chunks | the 4 MiB read | 1 failed, 28 passed |
| `_complete_rows` reads from offset 0 | `[decisions]` x3, `[requests]` x3 | 6 failed, 23 passed |
| `Broker.stop` drains no lent proxy | the final row x3 | 3 failed, 26 passed |

**Part B, gap measured.** `report_block` read the ledger into one list and published it as `jobserver_ledger`.
Ledger: ticks and admission waits scale, 1,000 elements, one acquire/release pair each, 40 pool moves
(`tests/unit/test_a_long_ledger_reports_in_bounded_memory.py::_write_ledger`); tracemalloc peak of `report_block`,
`len(json.dumps(block))`, base `52a6e0fc7`:

```text
rows    10000 peak   9,351,117 B  plane2 block  1,516,649 B
rows   100000 peak  62,108,925 B  plane2 block  9,796,649 B
rows  1000000 peak 593,392,117 B  plane2 block 92,596,649 B
```

**Part B, close measured.** `plane2/v4`: `report_block` streams the file per reduction and publishes
`jobserver_shares`, `jobserver_admission_wait_by_element` and `jobserver_pool_series` (first tick, each change, last
tick) instead of the list; `bga.correlate`, `bga.cli` (via `plane2.jobserver_admission_wait`) and `bga_timeline` read those, and derive the same three from a
`plane2/v3` report's raw list. `plane2/v3` is inventoried as read, never written (spec 32, architecture, contracts
guide); the disclosure policy and the bundle's command paths cover both ids.

```text
rows    10000 peak   3,587,725 B  plane2 block    412,943 B
rows    50000 peak   3,227,269 B  plane2 block    413,946 B
rows  1000000 peak   3,227,149 B  plane2 block    414,947 B
$ python3 -m pytest -n 1 -q tests/unit/test_a_long_ledger_reports_in_bounded_memory.py
5 passed in 8.56s
```

| B mutation | reddened | count |
|---|---|---|
| publish the raw list | peak, block size | 2 failed, 3 passed |
| reduce from `read_jobserver_ledger` (a list), publish nothing | peak | 1 failed, 4 passed |
| series keeps every tick | peak, block size, timeline | 3 failed, 2 passed |
| series drops the last tick | timeline | 1 failed, 4 passed |
| idle at `busy <= capacity - 1` | correlate | 1 failed, 4 passed |
| waits keyed, not summed | correlate, admission wait | 2 failed, 3 passed |
| v3 fallback: no shares / no waits derived | correlate / correlate, admission wait | 1 / 2 failed |
| v3 fallback: timeline keeps every tick | timeline | 1 failed, 4 passed |

Bound: `report_block` holds O(elements + holds + pool moves), not O(rows) - `jobserver_holds` and the width series
keep every wrapper hold (UX-1514's exact p50/p95), so the guard fixes the holds and scales ticks and waits.
Surfaces beyond the Decision's list, all the `plane2/v4` bump's chain: `bga/{bundle,disclosure,run_store,schemas}.py`;
spec 32, `architecture.md`, `json-contracts.md`, `anonymized-bundle.md`, `in-step-parallelism.md`; `CHANGELOG.md`'s
Unreleased row (`breaking`); two goldens' `document_shape` (+2 leaves: one more contract id); seven tests' pinned ids.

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

Answered: Ruslan, 2026-12-02, "plane2.json publishes reductions".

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

**Part B, gap measured.** `report_block` read the ledger into one list, published it as `jobserver_ledger`, and kept
every hold row (dicts, sorted) for `jobserver_holds` and every wrapper event for the width series. tracemalloc peak of
`report_block` and `len(json.dumps(block))`, `python3 -m tests.unit.test_a_long_ledger_reports_in_bounded_memory
ticks|holds ROWS...` (`ticks`: ticks and admission waits scale, 1,000 elements; `holds`: acquire/release pairs over 40):

```text
52a6e0fc7  ticks rows 10000 / 100000 / 1000000  peak 9,351,117 / 62,108,925 / 593,392,117 B  block 1.5 / 9.8 / 92.6 MB
dafd42565  ticks rows 1000000  peak 3,227,149 B (the verifier's run: 3.6 MB)
dafd42565  holds rows 10000 / 50000 / 200000    peak 11,311,507 / 52,826,867 / 208,170,231 B  (~1,040 B a row)
```

**Part B, close measured.** `plane2/v4` (`plane2/v3` read, never written): `report_block` streams the file per
reduction and publishes `jobserver_shares`, `jobserver_admission_wait_by_element`, `jobserver_pool_series` and
`jobserver_rows_rejected`. The series keeps the first tick, each change and the last tick, so a plateau's interior
ticks are dropped. Holds pair in `t` order through a 1,024-row window and keep per group the completed durations
(`array('d')`, p50/p95 selected in place) plus one byte per hold; `peak_holders` is swept in a second pass through a
16-edge heap; the width series applies events through a 16-event heap per element and rebuilds an element whose rows
arrive further out of order. Rule, both shapes: `wait_us`, `pool`, `t_us` ints never bools, `element` a str,
`busy_cores` None or finite; the rest is counted in `jobserver_rows_rejected`. `bga.plane2.jobserver_reductions`
serves correlate, the CLI and the timeline, publishing or deriving from a v3 raw list. Against `52a6e0fc7`'s reducers,
5,000 random ledgers (clock steps, untimed, leaks, malformed, swapped rows): 0 differences.

```text
holds rows 10000 / 50000 / 1000000  peak 2,168,214 / 2,284,054 / 10,728,168 B  (17.8 B a hold past 50k)  block 0.20 MB
ticks rows 10000 / 50000 / 1000000  peak 2,532,219 / 2,171,219 / 2,170,163 B  block 0.41 MB
$ python3 -m pytest -n 1 -q tests/unit/test_a_long_ledger_reports_in_bounded_memory.py
8 passed in 21.59s
```

The guard runs at 10k/50k rows of each shape, tracemalloc not RSS: ticks within 1.1x, holds within 20 B a hold; the
1M rows above are hand runs of the command shown.

| B mutation | reddened | count |
|---|---|---|
| publish the raw list | ticks peak, block size, holds peak | 3 failed, 3 passed |
| keep the hold row dicts / p50 off a sorted list / no width window / keep emptied holder lists | holds peak | 1 failed each |
| series keeps every tick / drops the last tick | peak, size, timeline / timeline | 3 / 1 failed |
| `_count(wait_us)` relaxed (tools); element unchecked (bga) | malformed parity | 1 failed each |
| no `_count(pool)` in the tick | the shapes fixture raises | 3 errors |
| pair in file order; peak without its heap; no disorder rebuild | t-order pairing x2; tie peak; far-late row | 2 / 1 / 1 failed |
| v3 fallback: no shares / no waits / timeline every tick | correlate / correlate, waits / timeline | 1 / 2 / 1 failed |
| CLI derives from the raw list only | `test_reads_the_admission_wait_a_v4_report_publishes` | 1 failed, 4 passed |
| one copy only: bool or NaN `busy_cores`, float `wait_us`, series without its last tick | the two reducers agree (40 seeds) | 18 / 32 / 31 / 8 failed |
| `out_of_order` never counted / every row counted | the row behind the window | 1 failed each |
| Breaker 184: a 10**400 `busy_cores` raised OverflowError; both now reject past `sys.float_info.max` - reverted to `math.isfinite` (tools) / `< inf` (bga) | the reducers agree (huge ints added); `report_block` rejects the row | 37 / 22 failed; 1 failed |
| Breaker 184: three late releases counted 1 - the mark lowered by the late row popped first | late rows one by one | 1 failed |
| Breaker 184 suspect, real: a ledger grown between the passes raised IndexError - unguarded index | grown between passes | 1 failed |

`jobserver_holds.out_of_order` counts a row written more than 1,024 rows behind its `t` order, which may mispair.
`tools/jobserver` imports no `bga` (UX-1466), so the reduction stays in two copies, held equal on 40 seeded
ledgers of malformed rows.

Surfaces beyond the Decision's list, all the `plane2/v4` bump's chain: `bga/{bundle,disclosure,run_store,schemas}.py`;
spec 32, `architecture.md`, `json-contracts.md`, `anonymized-bundle.md`, `in-step-parallelism.md`; `CHANGELOG.md`'s
Unreleased row (`breaking`); two goldens' `document_shape`, the shard fixtures' stamp and two fold digests (stamp only:
the v3 stamp restores both); seven tests' pinned ids.

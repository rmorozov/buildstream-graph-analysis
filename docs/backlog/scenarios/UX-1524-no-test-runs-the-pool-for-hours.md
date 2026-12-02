# UX-1524: no test runs the pool for hours or past 200,000 ledger rows

**Priority:** Medium | **Status:** 🟡 In Progress | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_pool_reads_each_input_once_over_a_long_run.py`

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

Part A (part B, `report_block`'s raw list, is a later track). `tests/jobserver_longrun.py` drives the real `Broker`,
`AdmissionBroker` and `PoolController`'s `MemoryGate` on a scripted clock; each tick's seeded fault is none, an append
burst (5x), a truncate or a half-written last row. Confirmed: `_scan_decisions` and `_scan_requests` already tail
`_complete_rows` from an offset (UX-1531); the one whole-file reader left was `MemoryGate._sandboxes` (`readlines()`).

**Gap measured** (72a6d6d18's `memory.py`, `python3 tests/jobserver_longrun.py 1000000 1000 1000`):

```text
rows 1000000 elements 1000 ticks 544 max_row 276 B
max (read - appended) per reader: {'audit': 64, 'decisions': 43, 'requests': 10, 'sandboxes': 3102000, 'finished': 26}
bytes read: {'audit': 71877540, 'decisions': 3124215, 'requests': 4413330, 'sandboxes': 501009282, 'finished': 1177950}
final: [('controller', None, 'a broker owns the audit: its final row carries the verdict'), ('broker', True, None)]
wall 14.8s peak rss 37396 KiB
$ python3 -m pytest -n 0 -q tests/unit/test_the_pool_reads_each_input_once_over_a_long_run.py
3 failed, 18 passed in 2.25s      (sandboxes, seeds 0-2)
```

**Close measured**: `_sandboxes` tails from `_roots_offset` in 64 KiB reads, its map kept; it starts over, empty,
when the inode changed, the file is shorter than the offset, or the last 64 bytes consumed are no longer where they were
(the verifier's truncate-and-regrow probe: 192 of 400 new rows missing before, 0 after). `regular_file` opens and
`surrogateescape` decoding kept. Guard: 40,000 rows, 1,000 elements, 3 seeds, the gate's map checked against a whole
read every tick, plus the direct cases (regrown, shorter, replaced, torn, a 4 MiB first read).

```text
$ python3 tests/jobserver_longrun.py 1000000 1000 1000
max (read - allowed) per reader, <= 0 holds: {'audit': 0, 'decisions': 0, 'requests': 0, 'sandboxes': 0, 'finished': 0}
bytes read: {'audit': 71877540, 'decisions': 3124215, 'requests': 4413330, 'sandboxes': 22007347, 'finished': 1177950}
final: [... ('broker', True, None)]       wall 5.6s peak rss 36180 KiB
$ python3 -m pytest -n 1 -q tests/unit/test_the_pool_reads_each_input_once_over_a_long_run.py
29 passed in 3.86s
```

| mutation | reddened | count |
|---|---|---|
| `readlines()` back in `_sandboxes` | `[sandboxes]` x3, the 4 MiB read | 4 failed, 25 passed |
| the reset as `if False:` | regrown, shorter, replaced; the every-tick map x3 | 6 failed, 23 passed |
| advance by `len(chunk)`, not the complete rows | `[sandboxes]` x3 | 3 failed, 26 passed |
| drop the inode comparison | replaced | 1 failed, 28 passed |
| drop the last-bytes comparison | regrown | 1 failed, 28 passed |
| one `read()`, not 64 KiB chunks | the 4 MiB read (peak under 1 MiB) | 1 failed, 28 passed |
| re-read 100 bytes (one row) a tick | `[sandboxes]` x3 | 3 failed, 26 passed |
| `_complete_rows` reads from offset 0 | `[decisions]` x3, `[requests]` x3 | 6 failed, 23 passed |
| `Broker.stop` drains no lent proxy | the final row x3 | 3 failed, 26 passed |

Bound, per reader and tick: the bytes appended since its last call, plus its own torn last row (bytes past the last
newline then), plus the bytes it re-reads to know the file - 64 for the ledger audit and the gate, 0 for the rest.
Peak memory: asserted on the gate's read (tracemalloc, a 4 MiB log under 1 MiB); the map itself holds every pid a
decision row named, as the whole read did. Seen, not fixed (pool.py, another track's): `_complete_rows` keeps its
offset past a truncate, so `decisions` read 3.1 MB of the 22.0 MB `sandboxes` read from the same file.

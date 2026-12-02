# UX-1524: no test runs the pool for hours or past 200,000 ledger rows

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open, no guard named yet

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

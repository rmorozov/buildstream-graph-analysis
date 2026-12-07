# UX-1986: a recc statsd file with no counter line publishes measured zeros

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1979` | **Found by:** brk400b on #400 at 0b57f2dd, 2026-12-07 (finding 2; /mnt/project-files/steward-breaker-2026-12-04/brk400b/REPORT.md) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_recc_hits_and_misses_are_read_per_element.py::test_a_file_no_recc_counter_parsed_from_is_no_row_so_it_reads_missing`

## Motivation

UX-1979 skipped only a 0-byte file. A one-byte `\n`, a ` `, or a torn `recc.action_cache_h` beside 3 tree hits read metrics hits 0 and misses 0, with reason "tree and metrics disagree" (brk400b q8, 3 of 3). Real recc did not write one in any run; a sandbox can.

## Decomposition

Surfaces: `tools/native_trace/recc_cost.py` (`parse_statsd`, `write_sidecar`). Input classes: blank, whitespace, torn, and a file of non-counter gauges; a file with one counter line beside them.

## Required Fix

`parse_statsd` counts the lines that named a recc counter (`_counted`). `write_sidecar` drops that key and writes no row for a file with none, so the element reads `missing`.

## Out of Scope

A file cut by a filling bind (UX-1988).

## Acceptance Test

Each of the four files beside a hit file gives one row, the hit's, with no `_counted` key. UX-1979's 0-byte rule reddens it.

## Outcome

Restores: an element without counts reads missing, not zero (UX-1979's).

| Mutation | Guard |
|---|---|
| skip only a file that read 0 chars (UX-1979's rule) | 4 of 4 red |

A file past `MAX_STATSD_CHARS` with no counter line is now no row too, where it was one row with `read_cut`.

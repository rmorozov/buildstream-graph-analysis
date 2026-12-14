# UX-1984: a MemoryError from the recc sidecar fails a build that bst completes

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1978` | **Found by:** brk400b on #400 at 0b57f2dd, 2026-12-07 (finding 1; /mnt/project-files/steward-breaker-2026-12-04/brk400b/REPORT.md) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_recc_hits_and_misses_are_read_per_element.py::test_a_file_of_short_lines_is_parsed_in_memory_bounded_by_a_line_not_the_file`, `::test_a_sidecar_error_of_any_parse_kind_costs_the_metrics_half_not_the_copy_out`, `::test_an_interrupt_in_the_sidecar_still_leaves_the_copy_out`

## Motivation

A 16 MiB bind file of `1\n` lines under `prlimit --as=600MiB` raised `MemoryError` out of `run_traced_build` (brk400b q6, 3 of 3, on head and base): no decisions file, no sidecar. `write_sidecar` read the whole file and `splitlines()` made one object per 2-byte line, a 517 MiB peak. UX-1978 listed exception classes (`OSError`, `ValueError`, `ArithmeticError`), so `MemoryError` and `RecursionError` still escaped.

## Decomposition

Surfaces: `tools/native_trace/recc_cost.py` (`write_sidecar`, `_bounded_lines`), `tools/bst_native_build_tracer.py` (`_copy_invocation_log`). Input classes: many short lines; one line past `MAX_LINE`; a file past `MAX_STATSD_CHARS`; `MemoryError`, `RecursionError` and `KeyboardInterrupt` from the sidecar.

## Required Fix

Bound the metrics half as a whole. `_copy_invocation_log` suppresses `Exception` around `write_sidecar`, never `BaseException`, so an interrupt stays `CaptureInterrupted`. The parse streams: `readline(MAX_LINE + 1)` a line at a time, the rest of an over-long line drained, the file read to `MAX_STATSD_CHARS`.

## Out of Scope

The parse's wall time on hostile files (UX-1975).

## Acceptance Test

`write_sidecar` over 131,072 `1\n` lines peaks under 1 MiB in `tracemalloc`. `MemoryError` and `RecursionError` from the sidecar leave the copy-out complete, and `KeyboardInterrupt` still propagates. Each mutation reddens its guard.

## Outcome

Restores: nothing the capture does fails a build bst would complete (UX-1978's invariant, now bound by the half, not by a class list).

| `write_sidecar`, 16 MiB of `1\n` (8,388,608 lines), `/usr/bin/time` | max RSS | wall |
|---|---|---|
| before (0b57f2dd) | 546,136 KB | 6.72 s |
| after | 37,912 KB | 7.49 s |

| Mutation | Guard |
|---|---|
| `suppress(Exception)` → `suppress(OSError, ValueError, ArithmeticError)` | 2 red: `MemoryError`, `RecursionError` cases |
| `suppress(Exception)` → `suppress(BaseException)` | red: the interrupt is swallowed |
| `_bounded_lines` → `read()` then `splitlines(True)` | red: peak 17,046,416 bytes |

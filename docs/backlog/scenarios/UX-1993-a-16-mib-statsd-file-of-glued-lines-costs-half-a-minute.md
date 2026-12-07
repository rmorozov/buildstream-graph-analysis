# UX-1993: one 16 MiB statsd file of glued counter lines costs about 30 s of teardown

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** brk400c on #400 at 377c0a87, 2026-12-07 (finding 4; /mnt/project-files/steward-breaker-2026-12-04/brk400c/REPORT.md) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A 16 MiB bind file of glued counter lines took 29.53 s in teardown on head and 28.53 s on base, measured once each with brk400c's r3.py. Each line was 4075 chars holding 163 counters. 16 MiB of single-counter lines takes 1.5-1.9 s. The bound is per file and the bind holds one file per sandbox, so N hostile sandboxes multiply it; N files was not measured. Only a hostile sandbox writes such lines. This is the per-line cost that UX-1975 names, read at the 16 MiB file bound.

## Decomposition

Surfaces: `tools/native_trace/recc_cost.py` (`_parse_line`, `_last_metric`, `write_sidecar`). Input classes: glued lines at `MAX_LINE`; N such files; valid files, which must not move.

## Required Fix

Bound the metrics half's parse in work, not only in bytes. Two candidates: a total glued-metric budget per capture, past which the rest of the files count as unparsed, or one linear pass per line in place of the rightmost-resync scan. Settle which in a Decision, with UX-1975.

## Out of Scope

Anything outside the recc fold and its sidecar.

## Acceptance Test

The r3.py glued file reads in under 3 s, N such files in under a stated total, and valid files read their counters unchanged. A mutation restoring the per-line scan reddens the timing guard.

# UX-2711: the anonymized export's time shift moves spans off the analyzer's grid

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** lane E's real exports, round 253, 2026-12-22 | **Serves:** R4, R5 | **Topic:** capture | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_analysis_commutes_with_anonymization.py::test_a_capture_off_the_analyzers_grid_commutes`

## Motivation

The analyzer rounds every instant to a 50 ms grid (`quantize_timestamp`), and the export moved the capture's first
instant to the canonical origin exactly. A shift that is not a multiple of 50 ms sends spans to other bins, so the far
side reads another build. On a real capture `untracked_head_us` read 2035000 at home and 2046511 on the far side.
Every fixture of the commutation guard started on the grid, so it passed.

## Decomposition

surfaces: `bga/bundle.py`'s clock origins
input classes: a capture whose first instant is on the grid, and off it
guards: analysis of the export equals the analysis at home, off the grid

## Required Fix

Shift by whole seconds: the first instant keeps its fraction of a second.

## Out of Scope

An epsilon that does not divide a second.

## Acceptance Test

A capture 283 ms off the second, its spans 30 ms apart, analyzes equal on both sides; an exact shift reddens it.

## Outcome (round 253, 2026-12-22)

`SHIFT_GRID_US` is one second: the origin is rounded down to it, so a delta to any grid that divides a second is kept.
On six real captures every duration and share of `bga analyze` is now equal on both sides. What still differs is the
dropped free text, the date, and the sweep's ties by name (`UX-2713`).

The bundle now holds the first instant's fraction of a second, under one second of the real date; `UX-2714` has the raw logs,
which hold all of it.

The commutation guard's topologies start 283 ms off the second. The mutation, an exact shift, reddens the off-grid capture
and the two guards that compute the shift themselves.

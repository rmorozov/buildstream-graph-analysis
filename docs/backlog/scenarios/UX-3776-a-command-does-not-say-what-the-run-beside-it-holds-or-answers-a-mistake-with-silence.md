# UX-3776: a command does not say what the run beside it holds, or answers a mistake with silence

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R1, R4, R6 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Lows:** `report` · message, `page` · message

**Guard:** none — open, no guard named yet

## Motivation

The run holds the fact and the answer does not use it. `analyze` calls the max-jobs value and the core count missing beside a run context that records both; `whatif` with nothing selected exits 0; a mistyped element gets no nearest name; the page draws two verdicts with one mark. Lane 5 of the overview of 2026-12-26 planned most of these together.

The lines that wait with it: `dev_lows.py --group report message`, `dev_lows.py --group page message`.

## Joined

Closed into this row in round 325; each file keeps its case and its reading.

- [`UX-1685`](UX-1685-the-viewer-has-no-marker-for-compares-host-speed-and-different-work-verdicts.md) the viewer has no marker for compare's host_speed and different_work verdicts. *Seen again: viewer draws square markers with the diamond polygon.*
- [`UX-1998`](UX-1998-the-capacity-note-says-max-jobs-and-cores-are-missing-beside-a-run-context-that-records-both.md) the capacity note says max-jobs and cores are missing beside a run-context that records both. *Seen again: capacity note ignores run-context's recorded max-jobs and cores.*
- [`UX-2937`](UX-2937-the-perfetto-refusal-blames-a-plane-the-timeline-does-not-need.md) the Perfetto refusal blames a plane the timeline does not need. *Filed after 2026-12-13, not run again.*
- [`UX-2942`](UX-2942-load-and-lost-core-seconds-print-a-times-sign.md) load and lost core-seconds print a times sign. *Filed after 2026-12-13, not run again.*
- [`UX-3086`](UX-3086-the-doctor-says-auto-traces-the-census-elements-alone.md) the doctor says auto pays for ptrace on the census's elements alone. *Filed after 2026-12-13, not run again.*
- [`UX-3186`](UX-3186-the-recc-finding-has-no-words-for-two-of-its-reasons.md) `recc-compiled-elsewhere` has no words for two of the reasons a recc block can carry. *Filed after 2026-12-13, not run again.*
- [`UX-3721`](UX-3721-whatif-with-nothing-selected-refuses-and-exits-0.md) `bga whatif` with nothing selected refuses and exits 0. *Filed after 2026-12-13, not run again.*
- [`UX-3722`](UX-3722-a-mistyped-element-gets-no-nearest-name.md) `whatif --element` and `blast` offer no nearest name for a mistyped element. *Filed after 2026-12-13, not run again.*

## Decomposition

surfaces: `bga/analyzer.py`, `bga/whatif.py`, `bga/blast.py`, `bga/findings.py`, `tools/bga_doctor.py`, `bga/viewer/`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Required Fix

Each answer reads the run's own fields before it calls one missing, and each refusal names what was wrong and exits as one.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

Each joined row's own Acceptance Test, as cells of one file for the commands and one for the page. Mutation: the run context not read.

# UX-3776: a command does not say what the run beside it holds, or answers a mistake with silence

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R1, R4, R6 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Lows:** `report` · message, `page` · message

**Guard:** `tests/unit/test_a_command_says_what_the_run_holds.py`, `tests/unit/test_the_views_that_draw.py`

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

## Outcome (round 333, 2026-12-26) — 🟢 Done

**Premise:** held for each joined row, on the tree of `UX-3622`'s Outcome.

```text
                               before                                               after
bga whatif RUN                 exit 0                                               exit 2
whatif --element core.bts      "Not in this run's graph: core.bts."                  the same, "Nearest to core.bts: core.bst."
blast core.bts                 "Resolved as a url", no name                          "Tried as a url, an element: none found", "Did you mean core.bst?"
view RUN --perfetto            "has only the processed report"                       "there is no build.log beside it"
capacity note, max_jobs 2      "missing: the --max-jobs value"                       "... (the 2 that the run context holds is the builder count)"
lost core-seconds, load        1.20×                                                 1.2
square, square-open, diamond   one polygon                                           three shapes
recc `missing`                 "recc metrics unavailable"                            what the capture asked, and where to look
doctor, --trace-spine=auto     "only for the elements the census says"               "... and for a sandbox that runs bazel"
```

- **`UX-1998`**: the checks still do not run on those two values. `max_jobs` there counts builders, and no tool of ours writes `cpu_accounting`; to read them as the
  `-j` and the host's cores would be a wrong input. The note says what they are.
- **`UX-1685`**: a snapshot that is no measurement was drawn as a square too, so with the verdicts' squares drawn one shape had two meanings. It is a cross now, and the
  fold under the chart says so.
- **`UX-2942`**: the three columns of the overcommitted windows are `count`. Every other declaration of cores keeps `ratio`, which `UX-341` chose and two older guards hold.
- **`UX-3722`**: `blast core.bts` exits 0 as before: its answer is that a run holds no includes, not that the name is missing. `blast zzz.bst` exits 2.
- **The Lows of the page's and the report's groups** went with their rows; `3ad8db3`, `d911fb0`, `955a9cb` and `c1793bd` end as dropped, each needs a contrived program.

### Mutations verified red and reverted (19)

| mutation | failed |
|---|---|
| the run context's builders not read; its CPUs not read | 1; 1 |
| nothing chosen exits 0; no nearest name; `.bst` counts as likeness; blast claims the url | 1; 1; 1; 1 |
| the refusal names Plane 2 again; a recc reason without words; the load a ratio | 1; 1; 1 |
| each of three misses that give names, unread; the directory counts; one name alone; the doctor without bazel; `partial` without words | 1 each |
| the square drawn as the diamond; the cross as a square; the open square filled | 1; 1; 1 |

### Deviation from the Required Fix

Exit 0 for an empty `whatif` was in nine older tests; they ask for an element now, or for the 2. `blast` on a url that no source has still says "Resolved as a url", which is how it was read.

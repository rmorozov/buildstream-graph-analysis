# UX-1912: a make that remakes its makefile under the make wrapper exits 127

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 206's breaker, 2026-12-06 (on main since `UX-1512`'s `as`) | **Serves:** R5, R1 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** test_a_make_that_remakes_its_makefile_restarts_through_the_wrapper.py

## Motivation

`bga-token as` execs the real make in the wrapper's own pid with argv[0] `make`. When make remakes an included
makefile it re-execs argv[0], which resolves to the wrapper again in the same pid, and the wrapper's re-entry check
(`BGA_WRAPPER_TOOL=make:$$`) stops it: `127 bga: make: wrapper re-entered itself`. Any make under a pool with an
`include` of a generated file failed this way, as did `UX-1854`'s re-exec mark and `UX-1799`'s pair behind it.

## Decomposition

surfaces: `bga_run_make`'s re-entry check in the wrappers' `_common.sh`
guards: makes 4.2.1, 4.3, 4.4.1; fifo and fd pools; no -j, a bare -j, -j1; a wrapper resolving to itself
track: bounded

## Required Fix

A make's re-exec comes back through the wrapper and runs; a wrapper that resolves to itself still stops.

## Out of Scope

The generic tool wrappers' own re-entry check (`bga_run`), which no tool re-execs through.

## Acceptance Test

`python3 -m pytest tests/unit/test_a_make_that_remakes_its_makefile_restarts_through_the_wrapper.py`: makes 4.2.1,
4.3 and 4.4.1, a fifo and an fd pool, no -j, a bare -j and -j1: rc 0 and the remade variable read.

## Outcome

Round 206, 2026-12-06.

**Gap.** The breaker's `remade.py` (4.3 on a `3,4` pool, `include inc.mk` remade, the wrapper on PATH):
`127  bga: make: wrapper re-entered itself`. The guard on the old check: `18 failed, 1 passed`.

**Close.** make exports `MAKE_RESTARTS` one higher into the image it re-execs, so the mark is
`make:$$:$MAKE_RESTARTS`: a re-exec differs, a wrapper resolving to itself does not. `remade.py`: `0 ran X=1`.
The guard: `19 passed`.

| mutation | red of 19 |
|---|---|
| the old mark, `make:$$` | 18 |
| no re-entry check | 1 (the unrestarted cell) |

**Deviation:** none.

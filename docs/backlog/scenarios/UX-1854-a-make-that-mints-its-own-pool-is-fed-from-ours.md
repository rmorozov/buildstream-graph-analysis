# UX-1854: a make that mints its own pool is fed from ours

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-1853 (CLI agreed; merges after it) | **Found by:** the below-make design, architect 2026-12-06 (`/mnt/project-files/below-make-enforcement/design.md` §6) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

However make arrives at a forced width, it builds its pool the same way: 4.2.1 and 4.3 `pipe()`, 4.4.1
`mkfifo("/tmp/GMfifo<pid>")`, then exactly N-1 `write(w, "+", 1)` before its first `pselect` (strace, 6 spellings x 3
versions, design §1). The prototype `proto/jsgate.c` drops that seed and feeds make's pool from ours: peak 8 -> 4 on
every cell, rc 0, 12 of 12 jobs, no `INTERNAL` line.

## Decomposition

surfaces: `tools/jobserver/client/jsgate.c` (new), `tools/native_trace/prebuilt.py` (`SOURCES`), the tracer's compile
step in `tools/bst_native_build_tracer.py`
guards: 4.2.1, 4.3, 4.4.1 under an outer `-j4`; the cells of design §1; a serial recursion under a forced `-j8` top; a
make that never asks for a token
gap: nothing below make sees the pool it mints
track: judgement (opus, systems) - design §3 points 1-4

## Required Fix

`jsgate.c`, as in design §3 points 1-4 (identity, seed, attach at the first swallowed byte, stop), built by
`prebuilt.py` and the tracer's compile step, and not yet loaded by the shim.

## Out of Scope

Loading it in the shim (`UX-1856`); bare `-j` after expansion, which mints no pool.

## Acceptance Test

`tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py`: `LD_PRELOAD` into 4.2.1, 4.3 and 4.4.1 under an
outer `-j4`, with the cells from design §1, a serial recursion (`$(MAKE) -C a && $(MAKE) -C b` under a forced `-j8`
top) and a make that never asks for a token: peak <= 4 where plain peaks 8; rc and the jobs run equal plain's; no
`INTERNAL` line from either make; the serial recursion's sub-makes peak above 1. The `UX-1846` and `UX-1848`
Acceptance Tests are cells here. Mutations: let the seed through (peak 8); drop the refill (`INTERNAL` line); spawn at
the first `pselect` (serial recursion peaks at 1).

# UX-2820: a bst that catches the signal and exits by itself still reads unbalanced

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 261's breaker, beside round 241's on the same file and class (`UX-2414`), 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3760; the guard is that row's

## Motivation

`UX-2654` reads `balanced: null` where a signal ended the build with tokens out: bga raised out of its wait, or `bst`'s
status is a signal's. Where the disk under the wrapped log is full, bga stops the build itself; a `bst` that catches the
interrupt and exits 255 reads `false`, as on main (`tr2.py TREE fullcatch`,
`/mnt/project-files/lane-p-round-261/books/`). A `bst` sent TERM (255) and one killed under a wrapper (247) read the same.

Round 241's line under the same path and class (a Ctrl-C inside `start_build` cuts a paused reader's report) changes no verdict.

## Decomposition

surfaces: `_signal_ended`, `run_traced_build` in `tools/bst_native_build_tracer.py`
inputs: bga's own stop, a TERM from outside, a kill under a wrapper; `bst` catching it or not
gap: the tracer asks `bst`'s status and its own wait, never its own stop

## Required Fix

A build bga itself stopped is one a signal ended, whatever status `bst` then gives. Decide whether a TERM from outside can
be told from a build that failed by itself; where it cannot, say so.

## Out of Scope

Accounting for the tokens those clients held.

## Acceptance Test

`tr2.py fullcatch` reads null with its unseen count; a `bst` that fails by itself with a token out still reads `false`. A
mutation that ignores bga's own stop reddens it.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3760`](UX-3760-the-pool-s-books-give-a-wrong-verdict-when-a-row-a-witness-or-a-holder-is-missing.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

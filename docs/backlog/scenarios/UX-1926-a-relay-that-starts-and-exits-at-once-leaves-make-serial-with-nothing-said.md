# UX-1926: a relay that starts and exits at once leaves make serial, with nothing said

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker brk398 on #398 (c01a7d0d, 59b4f464; /mnt/project-files/steward-breaker-2026-12-04/brk398/REPORT.md) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`BGA_TOKEN=/bin/false`, a pair vault of 4, inner `make -f in.mk -j8`, 12 jobs of 0.4 s: peak 1, 12 of 12 ran, 4.9 s
(1.2 s with a real relay), rc 0, vault 3/3, and no `bga:` line, on 4.2.1, 4.3 and 4.4.1. `jsgate.c`'s `spawn()` sees
only an exec that failed, so every seed byte is swallowed and nothing feeds make's pool; `attach_main`'s early
`return 2`s ("cannot attach", the vault as the pool, `--ctl` or `--done` the vault) reach the same path. No hang, no
overrun: concurrency is lost silently. Two suspects from the same pass, reasoned and not run: `stop()` re-entered by a
fatal signal while make waits on `done` closes fds the inner call closed (`g_ctl`, `g_done` reset only after); and
`count()` has no `getpid() == g_pid` check, unlike swallow and stop.

## Decomposition

surfaces: `spawn`, `stop`, `count` (`jsgate.c`), `attach_main` (`token.c`)
guards: a relay that exits at once and each early `return 2`; a fatal signal during stop's wait; a forked reader
gap: a relay that dies before its first answer is taken for a live one
track: judgement — let the seed through, or say so and run ungated

## Required Fix

A relay that exits before it answers lets the seed through with one `bga:` line, as a relay that cannot start does;
`stop()` closes each fd once, and `count()` runs only in make's own process.

## Out of Scope

A relay that never answers (`UX-1798`) and one that returns tokens while orphans run (`UX-1910`).

## Acceptance Test

brk398's cell with `BGA_TOKEN=/bin/false`: peak 4 or one `bga:` line naming the ungated make, on 4.2.1, 4.3 and
4.4.1. Mutation: the early-exit check removed (red).

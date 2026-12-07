# UX-1856: the jobserver loads the gate, and the classifier reads an attached relay as inside the pool

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** #380 merged, UX-1853, UX-1854, UX-1855 | **Found by:** the below-make design, architect 2026-12-06 (`/mnt/project-files/below-make-enforcement/design.md` §6) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

With `UX-1853..1855` in place the gate still runs nowhere: the shim's `LD_PRELOAD` holds `hook.so` alone, and
`pool_escapes.py` names every minted pool an escape, including one the gate fed.

## Decomposition

surfaces: `tools/native_trace/bwrap_shim.py`, `tools/native_trace/pool_escapes.py`, `docs/guides/jobserver.md`, the
protocol page
guards: an element whose Makefile forces `-j8`; `--jobserver off`
gap: the gate is built but not loaded; the classifier has no attach row
track: judgement - after #380's breaker pass, so a breaker failure names one preload

## Required Fix

The shim's `LD_PRELOAD` becomes `hook.so jsgate.so` under `--jobserver` only. `pool_escapes.py` reads a pool named by
an attached relay's rows, or by its START argv, as inside the pool at that `width`. `jobserver.md` and the protocol's
"Pool escapes" lose "a Makefile's `MAKEFLAGS += -jN` is still an escape". Closes `UX-1846` and `UX-1848`.

`UX-1799`'s residual lands here too: a make before 4.4 exec'd by absolute path under a make 4.4 parent skips the PATH
wrapper and stops on the inherited `fifo:` (rc 2). jsgate's constructor already reopens the auth before `main`, so for
a make that reads no `fifo:` it rewrites MAKEFLAGS to an fd pair on the same FIFO. A static make loads no preload and
stays a residual.

## Out of Scope

The win's measurement (`UX-1858`).

## Acceptance Test

`tests/unit/test_a_make_with_its_own_width_is_named_a_pool_escape.py` (extended): a capture of an element whose
Makefile forces `-j8` shows no escape row and one relay with width 8; with `--jobserver off` the gate is absent from
`LD_PRELOAD`. Mutations: the shim omits the gate (the escape row returns); the classifier ignores attach rows (an
escape row with a relay present).

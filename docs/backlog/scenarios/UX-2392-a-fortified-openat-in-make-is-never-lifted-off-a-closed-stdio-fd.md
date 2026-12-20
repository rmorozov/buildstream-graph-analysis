# UX-2392: a fortified openat in make is never lifted off a closed stdio fd

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 233 (lane S), breaker pass on 35cbdfd93, pre-existing on main b1386cade, 2026-12-19 (`laneS-round-233/attacks-fix.md`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

jsgate wraps `open`, `open64`, `openat`, `openat64`, `__open_2`, `__open64_2` and `dup`, but not `__openat_2` or
`__openat64_2`. A `-D_FORTIFY_SOURCE=2` make that opens its FIFO through `openat` with runtime flags therefore reaches
glibc's fortified entry, which is not wrapped, and lands the FIFO on a closed stdio fd.

```text
fat/make ff 2, fd 0 closed, base b1386cade-era jsgate:   fifo fd = 0
fat/make ff 2, fd 0 closed, head 35cbdfd93:              fifo fd = 0
```

## Decomposition

surfaces: `open` wrappers (`tools/jobserver/client/jsgate.c`), `__open_2` as the pattern
input classes: fortified make with a runtime-flag openat; fd 0, 1 and 2 closed; FIFO open through openat
guards: a fortified openat cell per the Acceptance Test
track: judgement - the wrapper forwards to glibc's own symbol, the same shape as `__open_2`

## Required Fix

Wrap `__openat_2` and `__openat64_2`, forwarding to glibc's own via `dlsym(RTLD_NEXT)`, then lift the result off a
closed stdio fd, as `__open_2` does.

## Out of Scope

- The open-family wrappers already present: unchanged.

## Acceptance Test

`tests/unit/test_jsgates_fortified_open_is_glibcs_own.py`: a fortified openat cell, `fat/make ff 2` with fd 0 closed,
lands the FIFO at fd at least 3. Mutating the new wrappers back out reddens it.

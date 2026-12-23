# UX-2392: a fortified openat in make is never lifted off a closed stdio fd

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 233 (lane S), breaker pass on 35cbdfd93, pre-existing on main b1386cade, 2026-12-19 (`laneS-round-233/attacks-fix.md`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_jsgates_fortified_open_is_glibcs_own.py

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

## Decision

```text
Route:     `__openat_2` and `__openat64_2` as `__open_2`: glibc's own through RTLD_NEXT, the result lifted.
Rejected:  none
Files:     tools/jobserver/client/jsgate.c
Size:      about 10
Guard:     tests/unit/test_jsgates_fortified_open_is_glibcs_own.py: a stand-in make's fortified openat, fds 0, 1, 2
Mutation:  the two wrappers removed
Class:     product
Invariant: no pool end on fds 0-2
Proof:     a missing symbol (musl) falls back to openat, as `__open_2` falls back to open.
Split:     with UX-2393
```

## Out of Scope

- The open-family wrappers already present: unchanged.

## Acceptance Test

`tests/unit/test_jsgates_fortified_open_is_glibcs_own.py`: a fortified openat cell, `fat/make ff 2` with fd 0 closed,
lands the FIFO at fd at least 3. Mutating the new wrappers back out reddens it.

## Attacks

### Pass 1, on the Decision (breaker design pass, `8751dc170`)

Drivers in `/mnt/project-files/lane-w-round-258/attacks/`; none in the repo.

No finding here; the shared code's are in `UX-2393`.

## Outcome (round 258, 2026-12-23) — 🟢 Done

**Premise:** held. A stand-in make built with `-D_FORTIFY_SOURCE=2` that opens its FIFO by `openat` with runtime flags put
it on the closed fd (0, 1 or 2); with the two wrappers it lands at 3 or above, for `__open_2` and `__openat_2` alike.

### Mutation verified red and reverted (1)

| mutation | reddened |
|---|---|
| the two wrappers renamed away | the three `openat` cells |

# UX-2390: a relayed make 4.4 with stdout and stderr closed, under output sync, lets a recipe write stderr

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-2291 | **Found by:** round 233 (lane S), breaker design pass 1 on protoA, 2026-12-19 (`laneS-round-233/attacks.md` #2) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py

## Motivation

UX-2291's fix gives an ungated make with fds 1 and 2 closed a read-only /dev/null on fd 2, inherited, so make 4.4's
`fifo:` write end lands above 2. make's check_io_state then reads stderr as usable and `-O` captures a recipe's
stderr into its tmpfile, so the recipe's write succeeds.

```text
relayed 4.4.1, fds 1+2 closed, `all: ; @echo x >&2`, -j4 -O{line,target,recurse}:   rc 0 (plain: rc 2)
the same, no -O:                                                                 rc 2
gated 4.4.1 -jN (the lift, no fill):                                             rc 2
`as --hold` (no -jN, -j1, SUBPOOL off/widen), -Otarget/-Oline, jsgate or not:      rc 0 (main: ungated 2, preloaded 0)
```

J3' read the other way: a build plain make fails, bga lets pass. Any make the relay or `as --hold` runs (the hold comes
ahead of `gate`, so no -jN gated makes too) with both streams closed under `-O` reaches it (`attacks-build.md` #1).

## Decomposition

surfaces: `stdio_hold` (`tools/jobserver/client/token.c`)
input classes: 4.4.1; fds 1+2 and 0+1+2 closed; -O line, target, recurse; relayed and `as --hold`
guards: the stdio-closed walk's stderr recipe cells
track: judgement - an ungated make cannot be lifted; the hold on fd 1 instead costs rc on every make that prints

## Required Fix

A 4.4.1 with fds 1+2 closed under `-O`, relayed or through `as --hold` (no -jN, gated or not), ends a recipe's
`echo x >&2` rc 2, with its pool's write end still above fd 2. The walk's `_whole()` cell (relayed plain line,
-Otarget, fds 1+2, expected `(0, 12)`) pins this defect and turns red with the fix.

## Decision

```text
Route:     UX-2393's (2): where jsgate is loaded `as --hold` and `relay` fill nothing, so make 4.4 sees both streams
             closed as plain make does, and the lift keeps its pool above 2.
Rejected:  - Fill fd 1 instead: rc 2 for every make that prints. - Fill nothing with no preload: the pool's write end is
             fd 2 again (UX-2291). - The pair for a relayed 4.4: its plain lines then get no pool (-2,-2).
Files:     tools/jobserver/client/token.c, tools/jobserver/client/jsgate.c
Size:      in UX-2393's
Guard:     tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py: stderr recipe, preloaded, `as --hold`
             and relayed (-j past 999999), each -O mode, rc 2
Mutation:  the hold taken whatever the probe says
Class:     product
Invariant: no pool end on fds 0-2
Proof:     as UX-2393's
Residual:  with no preload the relayed cell stays rc 0; `_whole()` keeps pinning it.
Split:     with UX-2393
```

## Out of Scope

- 4.2.1 and 4.3: plain `-jN -O` gives rc 0 there too.

## Acceptance Test

`test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py`: the relayed and no -jN stderr recipe cells under each
`-O` mode end rc 2, the talk cells still peak at most 4.

## Attacks

### Pass 1, on the Decision (breaker design pass, `8751dc170`)

Drivers in `/mnt/project-files/lane-w-round-258/attacks/`; none in the repo.

No finding here; the shared code's are in `UX-2393`.

## Outcome (round 258, 2026-12-23) — 🟢 Done

**Premise:** held. 4.4.1 with fds 1+2 closed, `echo x >&2` in a recipe, `-Oline`, `-Otarget` and `-Orecurse`:

```text
                                  main 443a2e8d1   this commit
held, jsgate loaded (no -jN)      rc 0             rc 2, as plain make
relayed, jsgate loaded            rc 0             rc 2
held or relayed, no preload       rc 0             rc 0 (the Residual; `_whole()` pins it)
```

### Mutation verified red and reverted (1)

| mutation | reddened |
|---|---|
| the hold taken whatever the probe says | the six cells |

### Deviation

The code is `UX-2393`'s: this commit is its guard. The Required Fix's cell with no preload stays, as the Decision says.

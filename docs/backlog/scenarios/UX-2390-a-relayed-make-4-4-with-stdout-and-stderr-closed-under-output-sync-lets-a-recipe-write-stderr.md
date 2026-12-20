# UX-2390: a relayed make 4.4 with stdout and stderr closed, under output sync, lets a recipe write stderr

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-2291 | **Found by:** round 233 (lane S), breaker design pass 1 on protoA, 2026-12-19 (`laneS-round-233/attacks.md` #2) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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

## Out of Scope

- 4.2.1 and 4.3: plain `-jN -O` gives rc 0 there too.

## Acceptance Test

`test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py`: the relayed and no -jN stderr recipe cells under each
`-O` mode end rc 2, the talk cells still peak at most 4.

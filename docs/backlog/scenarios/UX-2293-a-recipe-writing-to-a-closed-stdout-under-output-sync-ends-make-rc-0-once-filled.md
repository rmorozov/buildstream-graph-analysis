# UX-2293: a recipe writing to a closed stdout under output sync ends make rc 0 once filled

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 228 (lane W), the breaker's pass on UX-2063 (`08c9cfbf4`); pre-existing on UX-2059's fill, new on the dead-word route, 2026-12-18 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

jsgate's fill puts /dev/null on a closed fd 1, so under `-O` (target, line, recurse) a recipe `echo x` with
stdout closed writes into /dev/null and make ends rc 0; plain make ends rc 2 (`write error: stdout`).

```text
4.4.1 gated, fd 1 closed, `-j4 -Otarget`, recipe `@echo x`:   rc 0 (plain make: rc 2)
the same, no -O:                                              rc 2
```

J3' read the other way: a build plain make fails, bga lets pass.

## Decomposition

surfaces: `stdio_free` (`tools/jobserver/client/jsgate.c`)
input classes: `-O` line, target, recurse; fd 1 closed
guards: UX-2063's `test_a_recipe_writing_to_a_closed_stdout_still_fails`
track: judgement - whether the fill should reach make's children

## Required Fix

Under `-O`, a recipe writing to a closed stdout ends make rc 2 on the gated route, as plain make does.

## Out of Scope

- no `-O`: already rc 2 (UX-2063's guard).

## Acceptance Test

`test_a_recipe_writing_to_a_closed_stdout_still_fails` gains `-Otarget`, `-Oline` and `-Orecurse` cells, rc 2 each.

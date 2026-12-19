# UX-2293: a recipe writing to a closed stdout under output sync ends make rc 0 once filled

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 228 (lane W), the breaker's pass on UX-2063 (`08c9cfbf4`); pre-existing on UX-2059's fill, new on the dead-word route, 2026-12-18 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py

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

`test_a_recipe_writing_to_a_closed_stdout_still_fails` gains `-Otarget`, `-Oline` and `-Orecurse` cells and a gated
clean-auth route beside the dead-word and relayed ones, fd 1 and fds 1+2 closed, 4.2.1, 4.3 and 4.4.1: rc 2 each, a
constant (plain 4.2.1/4.3 `-j4 -O*` end 0 only because their own pipe takes fd 1).

## Outcome (round 233, 2026-12-19) — 🟢 Done

**Premise:** held — UX-2059's fill put a writable /dev/null on a closed fd 1, so under -O a recipe's `echo x` landed
there and make ended rc 0. UX-2063 removed the fill; this commit adds the cells.

### The gap, measured

jsgate.c at b9c799cbc, this commit's test file, `-k closed_stdout --tb=no -rf`:

```text
FAILED ...[gated, clean-4.4.1-fd 1--Otarget]  (and every gated, clean -O cell: 18)
FAILED ...[gated, dead word-4.2.1-fd 1--Otarget]  (4.2.1 and 4.3 dead word -O cells: 12)
30 failed, 42 passed in 10.76s
```

### After

```text
python3 -m pytest -n 3 -q tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py
382 passed in 146.99s (0:02:26)
```

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| (6) | restore the fd 1 fill (`/dev/null`, O_WRONLY, O_CLOEXEC, on a closed fd 1 at the constructor) | 36 failed, 36 passed: every gated -O cell, both auth routes, three versions |

### Deviation from the Required Fix

None. The relayed route holds too (stdio_hold leaves fd 1 closed); rc 2 is a constant, not plain make's rc.

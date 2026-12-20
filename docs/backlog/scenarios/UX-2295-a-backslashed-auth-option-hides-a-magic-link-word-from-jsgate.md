# UX-2295: a backslashed auth option hides a magic-link word from jsgate

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 228 (lane W), the breaker's pass 3 on UX-2063 (`ca78852a9`); pre-existing at `3f39e7b10`, 2026-12-18 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py

## Motivation

Make drops a backslash inside a MAKEFLAGS word, so `--jobserver\-auth=fifo:/dev/stdout` is make's auth word, while
jsgate's `auth_word` does not match it and its fill stands. 4.4.1, fd 1 closed, 8 x 0.2 s jobs:

```text
MAKEFLAGS=" --jobserver-auth=fifo:L --jobserver\-auth=fifo:/dev/stdout"   plain (0, 0.02 s)   gated (0, 1.42 s CPU)
```

J3': make reads the filled /dev/null as its pool and spins.

## Decomposition

surfaces: `auth_word`, `words_may_reach` (`tools/jobserver/client/jsgate.c`)
input classes: backslashes inside an auth word; fd 0, 1, 2 closed
guards: the split cells of UX-2063's held branch (`bfb722356`)
track: bounded - unescape before matching, or read any backslashed word as unsure

## Required Fix

A backslashed auth word naming `/dev/stdout`, fd 1 closed, runs gated as plain: rc equal, CPU < 0.5 s.

## Out of Scope

- the rest of the gated route: UX-2063's design.

## Acceptance Test

A gated 4.4.1 cell in `test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py`, MAKEFLAGS
` --jobserver-auth=fifo:{vault} --jobserver\-auth=fifo:/dev/stdout`, fd 1 closed: rc 0, 8 jobs, CPU < 0.5 s, and
"cannot open jobserver" on stderr, as plain make.

## Outcome (round 233, 2026-12-19) — 🟢 Done

**Premise:** held — on b9c799cbc jsgate's fill puts /dev/null on fd 1 (it reads no backslashed word), make opens
/dev/stdout, reads EOF as its pool and spins. UX-2063 removed the fill: nothing reads a `fifo:` word.

### The gap, measured

jsgate.c at b9c799cbc, this cell, `-p no:xdist --tb=line`:

```text
(0, 8, '2.89 s', 'in.mk:4: t0 err ...)        rc 0, 8 jobs, 2.89 s CPU, no "cannot open jobserver"
```

### After

```text
python3 -m pytest -n 3 -q tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py
385 passed in 146.11s (0:02:26)
```

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| (6) | restore the fd 1 fill | 1 failed: (0, 8, '2.89 s', ...), the base's numbers |

### Deviation from the Required Fix

None.

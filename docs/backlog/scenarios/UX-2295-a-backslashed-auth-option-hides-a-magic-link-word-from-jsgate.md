# UX-2295: a backslashed auth option hides a magic-link word from jsgate

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 228 (lane W), the breaker's pass 3 on UX-2063 (`ca78852a9`); pre-existing at `3f39e7b10`, 2026-12-18 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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
guards: UX-2063's `test_a_word_make_splits_otherwise_still_undoes_the_fill`
track: bounded - unescape before matching, or read any backslashed word as unsure

## Required Fix

A backslashed auth word naming `/dev/stdout`, fd 1 closed, runs gated as plain: rc equal, CPU < 0.5 s.

## Out of Scope

- an absolute magic-link word: UX-2063.

## Acceptance Test

A cell in `test_a_word_make_splits_otherwise_still_undoes_the_fill` with `--jobserver\-auth=fifo:/dev/stdout`.

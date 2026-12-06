# UX-1950: a signal after bga-token's own END on a failed exec writes exit=127 where the kernel says signal

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the round-208 verifier on UX-1861 (0ced25a35), 2026-12-06 (scratchpad probe_sig.sh) | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

On the 127 paths (`relay_uncapped`, `as_main` whose exec fails) `restore(old)` has unblocked signals before
`trace_self` runs. A SIGTERM after the write leaves the self END saying `exit=127` while the kernel and an outer
reap END say `signal:15`; the self END comes first, so the reap END is dropped. Measured with strace `-D`
delaying `close` by 2 s: paired record `self 127`, outer token rc 143. The `run` path returns still blocked.

## Decomposition

surfaces: `trace_self`, `reraise` and the 127 returns in `tools/jobserver/client/token.c`
guards: a SIGTERM between the self END and exit on each 127 path
track: bounded - block before the write, as `run` does

## Required Fix

On every path the self END is written with signals blocked, so the status it states is the one the process exits with.

## Out of Scope

The hook's own END (`UX-1860`).

## Acceptance Test

The verifier's probe as a test: the self END's exit= equals the outer reap END's. Mutation: the block removed (red).

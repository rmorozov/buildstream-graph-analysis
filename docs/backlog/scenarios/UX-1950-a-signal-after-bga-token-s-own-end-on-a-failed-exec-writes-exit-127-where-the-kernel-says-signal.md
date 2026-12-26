# UX-1950: a signal after bga-token's own END on a failed exec writes exit=127 where the kernel says signal

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the round-210 verifier on UX-1861 (0ced25a35), 2026-12-06 (scratchpad probe_sig.sh) | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3767; the guard is that row's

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

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3767`](UX-3767-a-command-run-through-our-client-starts-ends-or-is-recorded-otherwise-than-without-it.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): `strace -D -e inject=close:delay_enter=2s bga-token as make -- /nonexistent/x a`, SIGTERM once the self END appears.

```text
rc=143
src=self exit=127
```

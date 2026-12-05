# UX-1861: a wrapper's record never closes once it execs the static `bga-token`

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 204 (`UX-1658`), 2026-12-05 (`tests/fixtures/dtlto_link/pin.trace`) | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

A held-tool wrapper is a hooked `sh` that `exec`s `bga-token run` in its own pid (`UX-1512`). The token is static,
so the pid's START (the wrapper) never gets an END: every wrapped link, make and ninja leaves one open record in
its element, which `_active` counts as possibly alive to the trace's last finish. On `pin.trace` the wrapper
`sh .../ld.lld` (the first START of the run's pid) is open while its child lld is closed by the reap.

## Decomposition

surfaces: `tools/jobserver/client/token.c` (`run`, `relay` before they return), the pairing in
`tools/bst_native_build_tracer.py`
guards: a wrapped link; a token that is killed; a token run with no hook in the sandbox
track: judgement — the token writes its own `src=reap`-shaped END as it exits, or the tracer closes a pid whose chain
ends in an exec of `bga-token` at its last reap

## Required Fix

The record of a pid that became `bga-token` closes when the token exits.

## Out of Scope

The children's records (`UX-1658`).

## Acceptance Test

`pin.trace` re-recorded: no open record. Mutation: the token's own END removed (the wrapper open, red).

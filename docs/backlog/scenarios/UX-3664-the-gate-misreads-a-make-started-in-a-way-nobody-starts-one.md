# UX-3664: the gate misreads a make started in a way nobody starts one

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 313's breaker, 2026-12-25; its class first in round 258 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/jobserver/client/jsgate.c` · unrun-mode

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Two sightings of one class, neither from a real build. make 4.2.1 run by musl's own loader, `ld-musl --argv0 make make -B`, keeps the `fifo:` word it
cannot read and stops, since the gate finds the loader's words where it looks for make's. In round 258, with descriptors 0, 1 and 2 closed and
`-Otarget`, a recipe's `$(shell)` that writes to stderr fails a later job on 4.2.1 and 4.3.

## Decomposition

surfaces: `jsgate.c` `probed`, `may_set_width`
inputs: a loader in front of make, with `--argv0` and without; descriptors 0 to 2 closed
gap: how the program was started is assumed, not read
track: judgement — whether either is worth code

## Required Fix

Each start runs as it does without the gate, or the guide names it as unsupported.

## Out of Scope

A static make, which loads no gate.

## Acceptance Test

Both commands with the gate loaded exit as they do without it.

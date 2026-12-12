# UX-2045: jsgate.so links -ldl and needs GLIBC_2.34, so a musl or older-glibc sandbox may not load the gate

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 213, lane B close brief | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_prebuilt_preload_links_no_libc.py

## Motivation

A test build of `jsgate.so` needed GLIBC_2.38 (`__isoc23_strtol*`) and links `-ldl`. Lane F's hook is libc-neutral.
In a musl or glibc-below-2.34 sandbox the gate may not load, and the probe now turns that into a relay: a throughput
loss. The doctor's `jobserver-abs-make` hazard (a make by absolute path the gate does not load in) moves here
from UX-1856, closed in round 213 (review 50, finding 3).

## Decomposition

surfaces: the jsgate build (tools/jobserver/client)
guards: test_a_prebuilt_preload_links_no_libc.py (lane F's hook)
gap: the gate is built non-neutral where the hook is not
track: judgement - build it the way lane F's hook is built

## Required Fix

Build `jsgate.so` the way lane F's hook is built: libc-neutral, no `-ldl`, no symbol newer than the hook's.

## Out of Scope

Out of scope: the probe's relay fallback, which is correct when the gate does not load.

## Acceptance Test

`python3 -m pytest tests/unit/test_a_prebuilt_preload_links_no_libc.py -q` passes with `jsgate.so` in its scope, and
the built library names no GLIBC_2.34-or-later symbol. Mutation: `-ldl` linked back (red).

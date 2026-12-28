# UX-3961: a capture stops, or says the wrong thing, just before its build starts and just after it ends

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-3779 | **Found by:** rounds 332 and 335's breakers, 2026-12-26, pre-existing (`13addcc87`) but for the report's null block | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

**Lows:** `tracer` · stops · `tracer` · message

## Motivation

Four Lows of the tracer, two and two of one effect (`python3 tools/dev_lows.py --group tracer stops`, and `message`):

```text
RLIMIT_NPROC 5 to 8                    the pool starts, then bst cannot; the plain capture builds
a second capture to /dev/stdout        refused, naming a file neither run writes
--jobserver 4, nothing to build        the refused pool is on stderr only: plane2_coverage is null
Ctrl-C in the report of a log > 64 MiB the report's workers print tracebacks
```

## Decomposition

surfaces: `run_traced_build` (`start_build`, `_claimed`), the output lock, the report's coverage block, `_Workers`
inputs: a process limit and a file limit; `/dev/stdout` twice; a build that starts no process; SIGINT to the group
gap: what the capture needs for itself is not given back, or not told, at the build's edges
track: judgement — whether a pool is dropped and bst tried again is a second start of a build

## Required Fix

A build that a plain capture runs is run with `--jobserver` too, and each of the other three says what is so.

## Out of Scope

A host where the plain capture cannot start `bst` either.

## Acceptance Test

`RLIMIT_NPROC` from 4 to 12: each value where the plain capture builds also builds with `--jobserver 4`. One cell for each of the other three.

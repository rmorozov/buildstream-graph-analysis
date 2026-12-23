# UX-2752: a buildbox-casd behind a wrapper is read only under its exact name

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2440 | **Found by:** breaker, round 257, on PR 464 at `e69d4b2af`, 2026-12-23 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_sandbox_daemons_cpu_is_named.py`

**Invariant:** what was not read of the daemons' CPU is said, and a bound never claims less than was missed.

## Motivation

UX-2440's sampler follows a wrapper to the real daemon only when that is a direct child whose name is `buildbox-casd`.
A wrapper that runs `buildbox-casd.real`, or `timeout 60 buildbox-casd`, leaves the daemon and every `buildbox-fuse`
unread. With a wrapper that used some CPU itself, on 1.50 s of real daemon CPU:

```text
dot-real-busywrap  casd=50000 fuse=None unread=0 faults=0
  Sandbox daemons: 0.05s CPU outside every element, up to 0.00s more not read (no buildbox-fuse was seen)
```

The bound is right when the wrapper reaps the daemon before the last read, and 0 when the daemon is still alive.

## Decomposition

surfaces: `tools/sandbox_daemons.py`
input classes: a wrapper that forks another name; one through `timeout`; one that execs; a daemon alive at the last read
gap: a wrapped daemon reads as nearly free
track: judgement

## Required Fix

Follow the wrapper's descendants instead of one exact name, or publish the unread bound as unknown while a daemon has a
live child that is not read.

## Out of Scope

The three ordering Lows of the same pass, in round 257's record.

## Acceptance Test

With each wrapper above, the daemon's CPU is in its figure or in the bound, and no figure counts it twice.

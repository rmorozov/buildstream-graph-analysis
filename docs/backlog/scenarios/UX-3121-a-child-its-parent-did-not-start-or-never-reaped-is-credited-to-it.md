# UX-3121: a daemon's child that another process adopted, or nobody reaped, is credited to its first parent

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 278's breaker, 2026-12-23, pre-existing, beside round 255's on the same file and class (`UX-2414`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `daemons` · wrong-figure, `daemons` · wrong-element

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`tools/sandbox_daemons.py` keeps the first parent it saw a process under and takes it for the reaper. Four cases with real processes;
the shipped `buildbox-casd` was seen in none of them while it started up:

```text
casd ignores SIGCHLD, so the kernel drops its children's times     0.40 s missed, unread 0
casd is a subreaper and adopts a dead wrapper's fuse               0.40 s in the figure and again in the bound
casd leaves and a stranger takes its pid within one gap            the stranger's 0.4 s child in the bound
casd's main thread exits, its others run on                        0.57 s in the figure and again in the bound
```

## Joined in round 325

Raised from Low (`UX-3751`): rounds 255, 257 and 278 each found the same accounting wrong for a process that changes between two reads.

## Decomposition

surfaces: `Daemons._keep`, `Daemons._leave`, `Daemons._children` in `tools/sandbox_daemons.py`
inputs: SIGCHLD ignored; a subreaper; a pid reused within a gap; a leader thread gone, against a group exit under way
gap: the first errs down, the others up

## Required Fix

A child's CPU is taken from the unread of the process that reaped it, and from no other's.

## Out of Scope

An orphan's CPU after its last read.

## Acceptance Test

Each case above reads its CPU once. A mutation back to the first parent reddens it.

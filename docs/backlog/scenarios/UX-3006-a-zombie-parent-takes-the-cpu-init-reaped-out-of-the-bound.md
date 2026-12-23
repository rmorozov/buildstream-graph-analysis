# UX-3006: a zombie parent takes CPU that init reaped out of the daemons' bound

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 271's breaker, 2026-12-23, pre-existing | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`Daemons._leave` in `tools/sandbox_daemons.py` takes what a gone fuse was read at from the unread of the casd that started it,
whoever reaped it. A casd killed and not yet waited for still answers a read; its fuse is reaped by init, and the credit hides CPU
the casd had reaped unread. A casd that reaped 0.3 s from a sandbox, then dies with a 0.3 s fuse alive, us of `unread_us`:

```text
casd a zombie at the read      290000 before    0 after the fuse left
casd waited for at once        300000 kept
```

## Decomposition

surfaces: `stat`, `Daemons._settle`, `Daemons._leave` in `tools/sandbox_daemons.py`
inputs: a casd and a wrapper, each a zombie and waited for; its child reaped by it and by init; the window bst leaves a casd unwaited
gap: the bound claims less than was missed at a teardown that waits late

## Required Fix

A process that casd did not reap is not taken from casd's unread.

## Out of Scope

An orphan's CPU after its last read.

## Acceptance Test

With the zombie casd above the bound stays at 0.3 s. A mutation that credits a zombie parent reddens it.

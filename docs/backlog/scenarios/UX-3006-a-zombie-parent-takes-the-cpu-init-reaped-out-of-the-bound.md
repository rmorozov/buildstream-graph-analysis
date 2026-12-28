# UX-3006: a zombie parent takes CPU that init reaped out of the daemons' bound

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 271's breaker, 2026-12-23, pre-existing | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_daemons_bound_follows_who_reaped_whom.py`

**Invariant:** what was not read of the daemons' CPU is said, and a bound never claims less than was missed.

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

## Outcome (round 278, 2026-12-23) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

A casd that reaped 0.3 s from a `cp`, killed and not waited for, its 0.3 s fuse then reaped by init; us of `unread_us`:

```text
                         before the fuse left    after
main                     300000                  10000
here                     300000                  300000
```

What a gone child was read at is held until its parent's next read, and dropped if that read finds the parent a zombie.

### Mutations verified red and reverted (2)

| mutation | reddened |
|---|---|
| a zombie parent credited | both cells of `test_a_zombie_parent_is_credited_with_no_child_init_reaped` |
| a gone child credited before its parent is read | the same |

**Deviation:** a child that leaves in the same gap its parent dies in stays in the bound, whoever reaped it: not known, so it errs up.
So does a casd whose main thread left the others running, which reads as a zombie too: telling it apart by its thread count credited
init's reaping to a dying casd of 8 threads in 2 of 34 kills, so it was taken out again (`UX-3121`).

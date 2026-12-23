# UX-2658: a few seconds of memory pressure can keep a patched bst's floor off for the rest of the build

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** UX-2670's sixth breaker pass, on the merged batch, 2026-12-22 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`UX-2670`'s byte says memory binds from a memory withdraw until the pool is as wide as before it. The pool comes back
only once `pool + 1` builds ran at one tick (`_may_return`). With fewer builders than that, or builds that spend time
outside their sandbox, it never does, and the byte stays `1` with memory free. The real controller, gate and scheduler
on a scripted `/proc`, 32 slots, 118 GiB, 3 s builds with 0.5 s outside the sandbox on each side, 3 s of pressure at 5 s
and a wide element from 60 s:

```text
$ T=<tree> TREE=<tree> python3 stick.py 32 32 0.5 3 1200 2
scarce ticks 4781 of 4800; min pool 27, end pool 28; wide jobs 1.0 (without the pressure 25); least free 114.8 GiB
  seeds 1-5 all stick; 16 slots with 12 builders: 5 of 5, wide 2.0 for 13. 0.2 and 0.3 s outside recover in 390-490 s
  `_before_memory` left out of the byte: 22 and 6 wide jobs, the pool still at 28 and 8
main 6ac0ecaca: no byte, the pool at 27 too, wide 1.0
```

So such a build loses `UX-2670`'s width and is where main is, not below it.

## Decomposition

surfaces: `tools/jobserver/controller.py` (`_say_scarce`), `tools/jobserver/memory.py` (`_may_return`),
`docs/guides/jobserver.md`, `docs/design/jobserver-protocol.md`
guards: the case above, and `UX-2670`'s `x3.py`, a pool taken by pressure and grown back
gap: the byte waits for a return that needs more builds at once than the build may have
track: one, systems, with a design first

## Required Fix

The byte's withdraw half ends when memory no longer binds, whether or not the pool came back, and no token that rests
is then taken as unread.

**Invariant:** `UX-2670`'s Joined cells: a pool taken by memory never falls again with memory free.

## Out of Scope

`UX-2670`'s three Residuals; the width the pool returns to.

## Acceptance Test

The two cases above: the wide element runs at more than half its unpressed width in the second half of the build, and
`a1.py`'s two rows and `x3.py` read as `UX-2670` states; mutation: today's condition, and the case reds (container).

## Breaker Lows

- low · `tools/jobserver/controller.py` · capacity · the byte reads `0` in a memory withdraw while the pool is above the capacity less one; six runs of six then died where main lives, none with CPU pressure read · `e.py 16 10 40`

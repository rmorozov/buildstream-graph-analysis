# UX-2658: a few seconds of memory pressure can keep a patched bst's floor off for the rest of the build

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** UX-2670's sixth breaker pass, on the merged batch, 2026-12-22 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_while_memory_binds_a_token_starts_a_build.py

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

## Decision

```text
Route:     the byte falls once the pool is as wide as before the withdraw, or once 120 s in all have gone by in which
             a return wanted only builds (`MemoryGate.lacks_builds`): the add's sum fits, no live job is past both its
             element's finished peak and 512 MiB, and over half of `pool + 1` builds are live. A return, which comes
             after 60 s, starts the count again; a tick that asks the gate nothing counts nothing. The capacity no longer ends it.
Rejected:  - A plain 120 s since the last token taken or back (v1): a job of 125 s holds the return, the byte falls with
             it, and the pool stayed at 5 of 15 to the end, where the byte would have brought all 15 back.
           - No byte while the pool returns: the wide element takes what comes back (`UX-2670`, pass 3).
           - A return on fewer than `pool + 1` builds: a giant still configuring beside a few is given width (UX-2664).
Files:     tools/jobserver/controller.py, tools/jobserver/memory.py, docs/design/jobserver-protocol.md, docs/guides/jobserver.md
Guard:     tests/unit/test_while_memory_binds_a_token_starts_a_build.py
Mutation:  each part of the condition dropped, the count restarted or kept wrongly, the capacity clause back
Class:     product
Proof:     who may take a token once the byte falls: the wide element, as with no pressure at all; the gate still takes a
             held token at a short tick. The byte is `1` again at the next withdraw, before its token is gone.
Split:     one track
```

## Attacks

```text
Pass 1    on v1: 0 new Highs. 1 Medium, the rejected route above; 1 Low, the byte `0` beside a withdraw held. Both answered
Pass 2    on this route: 0 new Highs, 2 Mediums and a Low, the Residuals. Held: 52 random draws with no token lost, 16
          whole graphs that read as before the change, 18000 ticks with clock steps, no exception
Pass 3    the steward's, joined with rounds 253 and 254: 1 new High. No tick over the pressure bound asks the gate, so its
          last answer stood and the pressure itself counted: the byte fell 40 s after 100 s of it, at pool 0, and the
          floor kept the pool there. The answer is now cleared at the start of each tick
```

```text
Residual:  - Builds thin out for two minutes and then flood in: the pool stays where it was (22 of 31, 5551 builds; with
             the byte kept 8712; with no byte 5442). In none of the 16 whole graphs.
           - Builds with 4 s or more outside the sandbox on each side of 3 s inside it hold tokens the gate cannot see, so
             the count never runs and a wide element with a small endless job stays 1.0 wide, as on main.
           - The byte falling opens `UX-2670`'s second Residual again: links with none seen before ran out of memory in
             2 of 52 draws where the stuck byte, and main, had lived.
```

## Out of Scope

`UX-2670`'s three Residuals; the width the pool returns to.

## Acceptance Test

The two cases above: the wide element runs at more than half its unpressed width in the second half of the build, and
`a1.py`'s two rows and `x3.py` read as `UX-2670` states; mutation: today's condition, and the case reds (container).

## Outcome (round 256, 2026-12-23) — 🟢 Done

**Premise:** held.

### The gap, measured

`stick.py C BUILDERS OUTSIDE_S PRESSURE_S END_S GROW`, the real controller, gate and scheduler on a scripted `/proc`, 118 GiB:

```text
$ TREE=<tree> PYTHONPATH=. python3 stick.py 32 32 0.5 3 1200 2      scarce 4781 of 4800 ticks, 1.0 wide in the second half
$ TREE=<tree> PYTHONPATH=. python3 stick.py 16 12 0 3               scarce 4781 of 4800 ticks, 2.0 wide
```

### After

```text
32 32 0.5 3 1200 2, seeds 1-3    scarce 879, 732, 733 ticks, none in the second half; 22.0, 23.4, 22.8 wide
16 12 0 3                        scarce 497 ticks, none in the second half; 10.0 wide, as with no byte
pool after pressure with a 125 s job holding its return (`b.py 16 16 6 .7 11 125 1500`)   15 of 15 at 780 s, as before
9 GiB links at 300 s in that build (`AT=300 LK=9 b.py 32 32 5 .7 10 135 420`)             3 of 3 survive; v1 0 of 3
```

Pressure of 100 s and more, a wide element from 400 s (`GATE=1 WIDE=400 tr.py C BUILDERS PRESSURE_S 1500`, pass 3's driver):

```text
                 with the stale answer       now                         the byte never timed out, 8d9647085
16 16 100        pool 5 of 15, 1479 builds   15, 2746                    15, 2746
32 32 100        8 of 31, 2971               23 and rising, 5381         23 and rising, 5381
32 32 300        8 of 31, 2485               19 and rising, 3987
```

The filed Low is closed too: `e.py 16 10 60` has no tick with the byte `0` in a memory withdraw. No real build was run: every
reading is the model's.

### Mutations verified red and reverted (14)

| mutation | reddened |
|---|---|
| no end but the width (the defect filed) | the width that does not come back |
| the capacity ends it (the Low filed) | the pool wider than the capacity |
| the width no longer ends it | the byte holds until as wide as before |
| the count not restarted by a wider pool; restarted by any change; the widest forgotten; kept over a withdraw; 60 s | the width that does not come back |
| all time counts | a large job grows, few builds run, a withdraw is held |
| the sum, the large job, or the half dropped | that case alone |
| the withdraw half left out of the byte | the time a return waits |
| the answer not cleared each tick (pass 3's High) | the pressure itself |

### Deviation from the Required Fix

The byte still waits for the pool, up to two minutes of builds that could have brought it back: dropping it with the memory
free loses the pool for good. The three Residuals above are the price. `docs/design/jobserver-protocol.md` said `pool + 3`
of the largest job where the byte's sum is `pool + 2`; corrected.

## Breaker Lows

- low · `tools/jobserver/controller.py` · capacity · the byte reads `0` in a memory withdraw while the pool is above the capacity less one; six runs of six then died where main lives, none with CPU pressure read · `e.py 16 10 40`

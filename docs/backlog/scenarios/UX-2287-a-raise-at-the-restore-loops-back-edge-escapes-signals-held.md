# UX-2287: a raise at the restore loop's back-edge escapes signals held

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 226 implementer, 2026-12-18 (breaker pass 3 fix: adding SIGQUIT to `_HELD` moved the walk onto it) | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_an_interrupt_at_any_check_point_leaves_the_teardowns_mask_and_handlers.py`

## Motivation

`_signals_held`' restore loop (`tools/jobserver/_io.py:286-296`, UX-1700) retries a restore that a raise cut short, but a raise landing at the loop's back-edge, between one try's `break` check and the next, leaves the `try` and escapes with a handler not restored. `test_an_interrupt_at_any_check_point_leaves_the_teardowns_mask_and_handlers.py` fails seeds 141, 151 and 263 of 300 at round 226's head with `_io.py` unchanged from main; CI's fixed seeds miss them. Raising `_RESTORE_TRIES` does not help. Because of this SIGQUIT stays out of `_HELD`, so under the scenario lab's model a QUIT during a token write outside the teardown is not held.

## Decomposition

surfaces: tools/jobserver/_io.py, the check-point walk test
guards: the walk at the three seeds
gap: the restore is not atomic against a check point
track: systems code; designed before built (UX-1904)

## Required Fix

Make the restore atomic against Python check points, for example by doing it under a blocked mask with C-level calls only, then add SIGQUIT to `_HELD`.

## Out of Scope

Signals other than INT, TERM, HUP and QUIT.

## Acceptance Test

The walk passes seeds 141, 151 and 263 with SIGQUIT in `_HELD`, and goes red at those seeds under the old loop.

## Decision

**Invariant:** when `_signals_held` or `_teardown_signals` ends, by whatever raise, each deferred signal is on the caller's
own handler and the mask is the caller's.

The handlers are swapped, in and back, by one C call (`tuple(map(signal, ...))`), so there is no back-edge between two of
them. SIGQUIT joins `_HELD`. `tools/jobserver/shutdown.py` had the same two loops and takes the same two helpers.

```text
Proof: who may run Python between two handlers? CPython calls handlers at check points of the main thread's bytecode, and
       map() over a C function has none; the walk lands nothing there.
Proof: who may still cut the call? signal() itself checks for a pending signal after its swap, and the mask holds only what
       this thread would take: one another thread took raises there. The call runs again, twice at most, and the first
       raise goes on. A cut swap in raises too, and the end of its block puts every handler back.
Proof: two signals another thread took may raise in two calls. The swap back runs in the `finally` of the call before it, and
       `_teardown_signals`' entry is inside the `try` whose end gives the handlers back.
Proof: the caller's handlers are read under the mask, so one that a last handler changed is the one put back.
Proof: a signal pending as the handlers go back runs at the unmask, on the caller's handler; those held are replayed
       after it, a TERM before the rest, as before.
```

## Outcome

```text
random walks of two to four signals from INT, TERM, HUP and QUIT, both ways of taking them (seeds 0 to 1,499)
  main with QUIT in _HELD    seed 135 of the first 300 leaves a handler, in both ways
  the teardown's old loops   seeds 332, 442, 536, 796
  now                        0 of 1,500, _signals_held and _teardown_signals alike
```

The row's seeds 141, 151 and 263 were its walk's own; the walk has changed since, so the seeds above stand for them. The
guard walks 600 per region and cuts the C call at each of the four handlers.

| mutation | reddened |
|---|---|
| both files' old loops | 54 of 76 |
| the teardown's old loops alone | 26 of 76 |
| the call is not run again after a cut | 32 of 76 |
| the swap back skipped by a raise as the mask goes on | 2 of 36 |
| the handlers read before the mask, either file | 2 of 36 each |
| the guard built before the entry loop (as first pushed; CI) | 2 of 4 of UX-1655's: an interrupt there skipped the block |

The breaker's sender, two signals from another thread within 40 us of the entry, 40,000 blocks each:

```text
_teardown_signals    main 120 blocks end with a handler that swallows, now 0
_signals_held        0 that swallow; 2 end with a handler that forwards to the caller's
```

**Not covered:** a caller's handler that changes its own disposition as the swap runs is put back as it was: 1,283 to 1,639 of
20,000 on `_signals_held`, main 786 to 823. Two such signals inside the swap back itself leave handlers that forward. A signal held beside another is
dropped when two were held: one is replayed, a TERM first, as before.

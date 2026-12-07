# UX-1535: a second interrupt during pool teardown leaks a worker or its fds

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1526` | **Found by:** the round-182 breaker's second pass (`closeint3.py` 3,4 and F1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_second_interrupt_during_teardown_leaks_no_worker_or_fd.py` (the two pins, flipped and renamed)

## Motivation

`UX-1526`'s review fixes survive one interrupt in teardown, not two. A second `SIGINT` inside
`PoolShutdown.close`, while its `finally` handles the first, leaves all 9 FIFO fds open (`closeint3.py 3,4`:
`fifo fds still open after the with: 9`; with one interrupt, 0). A second one inside `PoolShutdown.stop`'s
`except`, before `worker._stop.set()`, skips that set: the worker thread runs on, `close` hands it the fds,
and neither ever closes.

## Decomposition

surfaces: `PoolShutdown.stop` and `PoolShutdown.close` in `tools/jobserver/pool.py`
guards: both `test_1535_...` pins assert the leak today; each turns red once fixed and becomes the guard
gap: a `KeyboardInterrupt` raised inside the handler of the first
track: bounded; the Required Fix names the mechanism, the pins name the result

## Required Fix

In `tools/jobserver/pool.py`, teardown's own bookkeeping cannot be interrupted part way: `close`'s identity
pass and its `finally`, and `stop`'s `worker._stop.set()`, run with `SIGINT` deferred (a handler that records
the signal and re-raises it once the step returns), or retry the step until it completes.

## Out of Scope

A first interrupt (`UX-1526`); an interrupt before `close` is entered, which no Python code can close.

## Acceptance Test

Both pins flip: `test_1535_a_second_interrupt_inside_close_leaves_every_fifo_fd_open` asserts 0 fds left;
`test_1535_a_second_interrupt_in_stops_handler_leaves_the_worker_running` asserts the worker stopped and its fds
closed. Mutation: drop the deferral (red).

## Outcome

**Round 186, 2026-12-04.** Two halves. `_teardown_signals()` spans `Pool.__exit__`, `PoolShutdown.stop` and
`close` (nested, they share one). It
swaps a recording handler in for every Python handler of SIGINT, SIGTERM and SIGHUP, with the signals masked
while it swaps. Inside a worker's own `stop` (`_Interrupts.step()`) the first signal raises through its
original handler. Anywhere else it is recorded, and one is re-sent once the teardown ends: a TERM if any came.
`_completed()` retries a bookkeeping step a raise cut short, up to 3 times: the handler's `worker._stop.set()`,
and close's per-fd identity-and-close pass.

### The gap, measured

```text
$ pytest -q tests/unit/test_a_second_interrupt_during_teardown_leaks_no_worker_or_fd.py   # 096c0fd03, the pins
2 passed       (9 FIFO fds left open; the twice-interrupted worker still alive)
```

### After

```text
$ pytest -q tests/unit/test_a_second_interrupt_during_teardown_leaks_no_worker_or_fd.py
7 passed       (0 fds left; the worker stopped; a real SIGINT or TERM in close waits for its 18 identity calls)
```

### Mutations verified red and reverted

| # | mutation | reddened |
|---|---|---|
| A1 | `_TRIES = 1`, no retry | both pins |
| A2 | `close`'s `with _teardown_signals()` dropped | `test_a_real_sigint_inside_close_waits_for_its_end` |
| A3 | `stop`'s `with _teardown_signals()` dropped | `test_a_real_sigint_in_an_interrupted_stops_bookkeeping_waits_for_its_rows` |
| A4 | the recorded signal never re-sent | the close test (no `KeyboardInterrupt`) |
| A5 | `first = first or _completed(...)`, which short-circuits | the close pin |
| A6 | `Pool.__exit__`'s guard dropped (breaker: a signal after `_close_fds` forgot its fds leaked 9) | `..._between_the_fds_forgotten_and_closed_waits` |
| A7 | `_DEFERRED = (SIGINT,)` (breaker M15) | the close test's SIGTERM case |
| A8 | the earliest pending signal re-sent, not a TERM (breaker: exit 130 where 143) | `test_a_term_waiting_behind_an_interrupt_is_the_one_re_sent` |
| A9 | the guard's entry lets a signal escape (breaker pass 2: 14 of 60 sniped SIGINTs skipped `_close`) | `..._at_the_guards_own_entry_still_waits_for_the_teardown` |
| A10 | no mask around the handler restore (breaker N2: 1225 of 20000 left SIGTERM swapped) | `..._during_the_handler_restore_leaves_no_handler_swapped` |
| A11 | `SIG_UNBLOCK` where `SIG_SETMASK, before` (breaker N10) | `test_the_teardown_gives_a_callers_own_mask_back` |
| A12 | the entry's interrupt dropped when the block raises too (breaker pass 3: 21 of 80 swallowed) | `test_an_entry_interrupt_outranks_an_error_the_block_raises` |
| A13 | `Pool.__exit__` tries its guarded close once (breaker pass 3: 8 of 60 skipped it) | `..._before_the_guard_is_in_place_still_closes` |
| A14 | the retried close's own error outranks the early interrupt (breaker pass 4: 3 of 580 swallowed) | `..._outranks_an_error_the_retried_close_raises` |
| A15 | `_on` stops forwarding once the guard is closed (Codex on #368: a worker thread takes the SIGINT mid-restore) | `..._another_thread_took_during_the_restore_still_restores_everything` |
| A16 | `guard.closed` never set / the mask not given back before the restore | the same test / `test_an_entry_cut_after_its_mask_still_gives_the_mask_back` |
| A17 | `closed` set before the mask goes back: survives; only a signal inside the swap's masked window tells them apart | none |

Breaker pass 1 (on the narrow version) found 7 failures; 5 sat in windows the widening closes, the sixth (a
second interrupt in the tracer's status write and copy) is `UX-1590`, and a storm suspect in `open_jobserver` is
`UX-1591`. Pass 2 re-ran them: 0 of 2000 (`onesig.py`, `reenter.py`), 0 of 20000 (`restore2.py`), 0 of 1000
(`storm.py`), `on_term` 200 of 200 (`twokinds.py`), 1 of 1500 (`tracer1.py`, the `UX-1590` step). Its one new
find, a signal at the guard's own entry, is A9. Pass 3 found A12, and measured the window still open before the guard's `try` (contextlib's `__enter__`, the
call into `__exit__`) at 8 of 60 sniped SIGINTs, against 3 of 60 before this row; `Pool.__exit__` now starts its guarded close
again, up to 3 times, when an interrupt lands before the guard is in place (A13). Pass 4 left 1 of 240 at `__exit__`'s own
loop header, and 5 of 580 a `KeyboardInterrupt` CPython drops inside a `WeakSet` callback (`_weakrefset.py:39`). Still open, by design: a signal before `Pool.__exit__`'s first
bytecode, and a press waits up to the remaining joins (6.35 s measured with all three workers held, `delay.py`).
Codex's P2 first got a retried restore; breaker pass 5 still left the mask blocked in 3 to 10 of 20000 and `_on` in place,
so the mask now goes back first, while `_on` still records, and a closed guard's `_on` forwards to the handler it replaced.
Scripts: /mnt/project-files/round-186-breaker/.
`UX-1640`'s harness pins (round 191) flipped at the merge with main: both schedules pass, and `UX-1535` left `kept_out`;
the close pin reddens with the deferral and the retry removed, the handler pin with `_completed(worker._stop.set)` a bare set.

### Deviation from the Required Fix

- The fix uses both a deferral and a retry. The synthetic raises in the pins are caught by the retry. A real
  signal is caught by the deferral, which the two real-signal tests guard.
- SIGTERM and SIGHUP are deferred as well as SIGINT, because the tracer's `on_term` raises the same
  `KeyboardInterrupt`.
- The deferral spans the whole teardown, not only the steps the Required Fix names. The opus verifier
  measured that the narrow form leaks: a real SIGINT between `except` and the deferral left all 9 fds open.
- Only one pending signal is re-sent, a TERM over an INT. A second one would cut the caller's own cleanup short.


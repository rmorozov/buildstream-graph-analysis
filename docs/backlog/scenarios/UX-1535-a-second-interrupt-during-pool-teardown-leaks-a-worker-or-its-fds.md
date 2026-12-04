# UX-1535: a second interrupt during pool teardown leaks a worker or its fds

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1526` | **Found by:** the round-182 breaker's second pass (`closeint3.py` 3,4 and F1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_second_interrupt_during_teardown_leaks_no_worker_or_fd.py`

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

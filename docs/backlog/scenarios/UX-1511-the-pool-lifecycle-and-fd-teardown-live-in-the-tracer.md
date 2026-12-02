# UX-1511: the pool's start, stop and fd teardown live in the tracer, outside the jobserver package

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-1466` | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`tools/jobserver` imports only the stdlib (`UX-1466`), but `tools/bst_native_build_tracer.py`
names the jobserver 235 times and owns the fd teardown and the status write
(`git grep -c jobserver`, 2026-12-01). Two of the six findings open on #362 at 18:22 sit there:
a failed status write skips teardown (five deleted FIFOs still open), and a timed-out
controller join is not propagated. The shutdown class (10 defects) ended in the package only
where `PoolShutdown` took one stop order.

## Decomposition

surfaces: `tools/bst_native_build_tracer.py`'s pool setup and teardown; `tools/jobserver/pool.py`'s `PoolShutdown`; `tools/jobserver/__init__.py`'s exported names
guards: a guard that the tracer calls one start and one stop; a teardown guard on a failing status write
gap: whether the status write and `copy_out` move in or stay outside the stop
track: bounded, after `UX-1494`

## Required Fix

One object in `tools/jobserver` owns the vault, the proxies, the threads and their fds from
start to the last close. The tracer calls `start` and `stop` and nothing between. A stop that
cannot prove its workers exited keeps their fds and says so.

## Out of Scope

Moving the wrappers (`UX-1519`).

## Acceptance Test

`run_traced_build` with `jobserver_status_path=/dev/full` leaves no FIFO open in
`/proc/self/fd`; the tracer names no pool fd. Mutations: close the vault before the join
(red), raise in the status write before teardown (red).

## Decision

Architect, 2026-12-02. #362's last commits already fixed both Motivation defects (UX-1462 Outcome:
an inner `finally` closes the pool fds around every report step; a controller past its join
is `_OUTLIVED`), so this row is the ownership move. It takes UX-1494's items 2-4 (EMFILE leaks
the vault fd, a close error replaces the original, an AST pin only), which sit in this teardown.
`test_only_the_tracer_reaches_the_jobserver.py` checks absolute imports only; the tracer's
relative `from .jobserver.pool import ...` passes it today.

```text
Route:     a context manager `Pool(PoolSpec)` in new tools/jobserver/lifecycle.py (pool.py untouched);
           __enter__ opens vault, controller, proxies, broker, admission and closes what it opened if it raises;
           pool.env() gives the pool's variables; pool.stop() is idempotent (PoolShutdown order) and returns a
           frozen PoolStopped snapshot; tracer order: stop, status writes from the snapshot, copy_out, warnings;
           __exit__ stops if needed, closes proxies, admission proxies and vault via PoolShutdown.close, unlinks;
           an outlived worker keeps its fds; a close error under an in-flight one is add_note'd, never replaces it
Rejected:  start/stop pair (the window before the tracer's finally is UX-1494 item 2 again); status writes and
           copy_out inside stop (tracer format in the package); Pool in pool.py (UX-1510 edits it in parallel);
           folding PoolShutdown into Pool (the harness drives it); ExitStack in the tracer; another AST pin
Files:     tools/jobserver/lifecycle.py (new); tools/jobserver/__init__.py; tools/bst_native_build_tracer.py;
           tests/unit/test_only_the_tracer_reaches_the_jobserver.py; tests/unit/test_the_pool_owns_its_fds_from_open_to_close.py (new);
           tests/unit/test_a_failing_report_step_still_closes_the_pool_fifos.py; retire the AST pins in
           test_a_live_worker_keeps_its_fds.py and test_the_pool_stops_in_one_order.py; renames in tests calling tracer.<pool name>
Guard:     tests/unit/test_the_pool_owns_its_fds_from_open_to_close.py - every FIFO fd Pool opens is closed once, by close
           when no pool thread lives, else by the last thread to exit; a raising start leaves none; the step's own error surfaces
Mutation:  close the vault before stop() joins; close without try/finally; start drops its cleanup; __exit__ raises the
           close error over the in-flight one; copy_out before stop; restore the tracer's relative pool import
Class:     product (R4)
Invariant: each pool fd is closed once - never under a live pool thread that may use it, never twice, never left open;
           seeded walk, 20 seeds, one fault each from {EMFILE at the k-th proxy, a tick past its join, ENOSPC on each
           status path, unlink raising, KeyboardInterrupt in the build}, os.close wrapped to catch a double close
```

Estimate: ~150 production lines, ~170 test lines; implementer on opus, opus verifier plus blind Haiku; breaker after merge.

## Outcome

# UX-1511: the pool's start, stop and fd teardown live in the tracer, outside the jobserver package

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-1494`, `UX-1466` | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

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

## Outcome

# UX-1510: no test interleaves the pool's actors or injects a fault at their syscalls, so review finds what the suite cannot

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-1492` | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4, R5 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

Rounds 179-181 found 73 jobserver defects; 48 came from Ruslan's 11 review passes on PRs
359, 362 and 361, every one reproduced by hand on real FIFOs and shells. Findings per pass
did not converge: #362 read 7, 5, 3, 3, 3 and #361 6, 4, 3, 3.

The suite's conservation walk, `tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py`
(`test_a_random_walk_keeps_the_sum_at_the_ceiling`, 20 seeds x 400 steps), drives `Broker`
alone, one step at a time: no wrapper shell, no controller or audit thread, no shutdown, no
failing syscall. The review classes are exactly what it leaves out - races at a boundary (6),
shutdown order (10), injected I/O faults (9), identity collisions (8).

## Decomposition

surfaces: a new `tests/jobserver_harness.py`; `tools/jobserver/pool.py`'s syscall sites (the `Put` SITES table, reads, ledger appends); `_common.sh`'s acquire and release
guards: one invariant checked after every step - vault + proxies + held = ceiling - 1, or an explicit unknown
gap: how to pause a real actor at a site - a seam per syscall in `pool.py`, `strace -e inject` or a `LD_PRELOAD` shim for the wrapper's `dd`
track: judgement; the architect names the invariant (`UX-1492`)

## Required Fix

A seeded harness that runs the real actors together - wrapper, broker, controller, audit,
`PoolShutdown` - under a scheduler that can pause any of them at every read, write and ledger
append, and injects EIO, ENOSPC, EINTR and a short result there. After every step it checks
the conservation invariant; at the end every token is home or the final row says unknown.
Replay each of the 48 review reproductions as a named seed.

## Out of Scope

Fixing what it finds: each defect it reproduces is filed as its own row. The compiled helper (`UX-1512`).

## Acceptance Test

The 48 review reproductions replay as named cases and pass on the merged head. Mutations:
revert `Put`'s landed count at one site (red), reorder `PoolShutdown` to books before admission
(red), drop the audit's re-read after the liveness test (red).

## Decision

## Outcome

# UX-1510: no test interleaves the pool's actors or injects a fault at their syscalls, so review finds what the suite cannot

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-1492` | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4, R5 | **Topic:** guards | **Area:** tools | **Shape:** mechanical | **Reading:** container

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

The 16 token-path review reproductions (Decision) replay as named cases and pass on the merged head. Mutations:
revert `Put`'s landed count at one site (red), reorder `PoolShutdown` to books before admission
(red), drop the audit's re-read after the liveness test (red).

## Decision

Architect, 2026-12-02.

```text
Route:     one test-side seam, 0 production lines: tests/jobserver_harness.py monkeypatches os, open, fcntl,
           threading, time, select and _pid_namespace_members in tools.jobserver.pool (and open in _jsonl) for a
           test; each passes through except at controlled sites (os.read, os.write, ledger append, FIONREAD,
           os.kill/readlink against a virtual two-namespace process table with colliding pids, Event.wait,
           Thread.join). The real actors run on their own threads from their real start(); one runs at a time,
           each parks at its next site, and a scheduler picks the next actor and fault from a seeded Random or a
           named script. Faults: EIO, ENOSPC, short write, EAGAIN, EINTR (writes), a join timeout. Virtual clock;
           a 5 s wall watchdog per handoff names the site. The client is a Python model of _common.sh's protocol
           (take, acquire row, give back, release row, killable between any two); the real shell is UX-1512's
Rejected:  a hook in pool.py's I/O helpers (production lines, and direct os.read calls bypass it); strace inject
           (needs ptrace, cannot pause one thread, not replayable); free-running fault threads (GIL picks the
           order); extending the serial Broker walk (cannot express a tick alive during stop); LD_PRELOAD on dd
Files:     tests/jobserver_harness.py (new); tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py (the serial
           walk replaced by test_a_seeded_walk_of_every_actor_under_faults_conserves_the_pool, 20 seeds x 300 steps,
           and test_the_walk_reaches_every_syscall_site, an AST list of pool.py's os.read/os.write/open/ioctl);
           tests/unit/test_each_review_reproduction_replays_under_the_harness.py (new, 16 named schedules)
Guard:     the walk - no step mints, none loses a token silently; the broker's final row says balanced only when
           every token is home, else unknown or its debt
Mutation:  Broker.tick books grant_n over .landed (#362 pool.py:1267); PoolShutdown stops the broker before admission
           (#362:1704); drop the holders.refresh() after the liveness test (#359:422); _drain_proxy back = got
Class:     product (R4)
Invariant: V vault, P proxies (FIONREAD outside the seam), H held by live clients, U unsent, D debt but undrained,
           O dead clients' owed, X refused-acquire tokens; after every step V+sum(P)+H <= pool <= ceiling-1; at
           quiescence V+sum(P)+H+U+D+O+X == pool; no pool I/O on an fd close has seen; no token moves after final,
           and balanced only when V == pool. Faults p~0.05 per site, join timeout p~0.1, every seed ends in stop+close
```

Seeds: 16 of the 48 review reproductions are interleavings or faults on the token path - #359 pool.py 258,
422, 973, 873, 398; #362 pool.py 1490, 1496, 1704, 1385, 1552, 1051, 1050, 1212, 1267, 1049, 202. Deferred: five
wrapper findings (#359 _common.sh 99, 158; #362 _common.sh 254, 98, 104) to UX-1512 through the client seam;
the tracer teardown (#362 tracer 3158) to UX-1511; the other 26 are argv, sizing, performance or evidence
findings, not interleavings. A new defect the walk finds is filed as its own row and its seed pinned
`xfail(strict=True)` naming it.

Estimate: ~580 lines (harness ~330, walk ~90, schedules ~160); implementer on opus; opus verifier plus blind Haiku.

## Outcome

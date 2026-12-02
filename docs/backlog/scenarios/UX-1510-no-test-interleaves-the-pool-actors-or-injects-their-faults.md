# UX-1510: no test interleaves the pool's actors or injects a fault at their syscalls, so review finds what the suite cannot

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-1492` | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4, R5 | **Topic:** guards | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** test_the_pool_never_holds_more_than_its_ceiling.py · test_each_review_reproduction_replays_under_the_harness.py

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

### The gap and the close, measured

```text
$ python3 -m pytest -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py -k random_walk  # 8c4484af
M1 tick books grant_n over .landed   20 passed      M2 broker stopped before admission   20 passed
M3 no refresh() after liveness       20 passed      M4 _drain_proxy back = got           20 failed
$ python3 -m pytest -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py  # after
26 passed in 1.78s    # the walk, 20 seeds x 300 steps; 14 syscall sites reached; a seed replays
$ python3 -m pytest -q tests/unit/test_each_review_reproduction_replays_under_the_harness.py
16 passed in 0.32s    # #359 258 422 973 873 398; #362 1490 1496 1704 1385 1552 1051 1050 1212 1267 1049 202
$ hunt.py 0 2000 (p 0.05, join 0.1) and 0 1500 (p 0.2, join 0.3)    # 3500 seeds, the walk unchanged
0 violations     # under M1 the same hunt reddens 38 of seeds 0-299: it can fail
```

Per-seed hit rate over seeds 0-299: M1 38, M3 68, M4 60. The four sites off the token path
(`read_plan_slack`, `read_plan_peak_rss`, `read_mem_available_bytes`, `_nspid`) are named, not reached.
A handoff held 6 s: `Stall: controller stalled after wait at _run_guarded:320` at 5.01 s.

### Mutations verified red and reverted (19)

Walk seeds red of 20; schedules red of 16; the first message. M1-M4 are the Decision's; R reverts the
review fix its schedule names; F is the harness's own claim.

| # | mutation | walk | schedules | first message |
|---|---|---|---|---|
| M1 | `Broker.tick` books `grant_n` over `.landed` | 4 | 1267 | the quiescent books sum to 6, short of the pool |
| M2 | `PoolShutdown`: controller, broker, then admission | 14 | 1704, 202 | broker final names 1 of a 7 shortfall |
| M3 | no `holders.refresh()` after the liveness test | 6 | 422 | refunded 1 for l.bst, which lost 0 |
| M4 | `_drain_proxy` `back = got` | 4 | none: no reproduction mints | V 10, pool 9; the surplus test's `8 == 6 - 1` |
| R258 | `note_done` keeps its holders open | 4 | 258 | refunded 3 for a.bst, which lost 2 |
| R973 | `_holder_element` joins any key on the pid map | 3 | 973, 873 | refunded a.bst's holder into b.bst's proxy |
| R873 | `_namespace_unsure` drops `inv and not pidns` | 1 | 873 | refunded a.bst's holder into b.bst's proxy |
| R398 | a partial inventory proves death | 1 | 398 | refunded 1 for a.bst, which lost 0 |
| R1490 | `Broker.stop` counts while its worker lives | 0 | 1490, 1385 | broker final names 0 of a 3 shortfall; 1385's `is None` |
| R1496 | `Broker.stop` exits no marker, no lent proxy | 0 | 1496 and 5 more | surplus 3 > the 0 clients minted |
| R1385 | `PoolShutdown.close` closes under a live worker | 0 | 1385, 1490, 1552 | write on fd 17 after close |
| R1552 | the controller's `stopped` not propagated | 0 | 1552 | its own assert: the broker's final row counted |
| R1050 | `_repay` forgets an unpaid remainder | 3 | 1050, 1051 | broker final names 1 of a 4 shortfall; the debt asserts |
| R1212 | a partial proxy refund skips its settle and row | 0 | 1212 | refunded 4 for a.bst, which lost 3 |
| R1049 | controller final reads `_dead_unpaid` as live | 0 | 1049 | controller final balanced, vault 0, pool 3 |
| R202 | an unreadable admission proxy is empty | 0 | 202 | broker final names 0 of a 1 shortfall |
| F1 | an unreached `os.read` added to `pool.py` | coverage | | `{('_never_called', 1540)} == set()` |
| F2 | the scheduler unseeded | replay | | the two traces differ |
| F3 | never quiescent | 20 | | a walk that judged nothing |

### Review fixes

The walk is MEDIUM in `tests/tiers.py` (2.13 / 2.27 / 2.43 s single-process). The site test is an exact
table of `pool.py`'s 50 `os.*`/`fcntl.*`/`select.*`/`open` sites by qualname, 15 paused and 35 exempt with
a why; a second test needs each paused one reached, interleaved and faulted by seed 10 of 20. Debt and
outstanding are judged apart; wrappers and sandboxes are zombies until reaped; reaped pids and namespaces
are reused; kill raises EPERM; a client row is torn until its write returns; a short read of 0 stays 0.

```text
$ hunt.py 0 300 <revert>       # pool.py mutated in memory; before at f0d93f84e, after at this commit
revert                                       before  after    seeds 0-19  named schedule
K1 Broker._note_unpaid a no-op               0/300   0/300    0/20        362_1049 with a broker: red
Z  _is_zombie always False                   0/300   113/300  8/20
R  _gone_holders `key in` for `is held`      0/300   0/300    0/20        359_422 a reused pid: red
F1 _read_tokens os.readv + open(os.devnull)  green   both site tests red, naming the two new sites
M1 (control) tick books grant_n over .landed         25/300
none                                         0/300   0/1000 (seeds 0-999)
```

The new pauses and faults found these. Each is kept out of the walk by name and pinned by a test that
expects the harness's `Violation` (the `keep-the-guards-able-to-fail` hook refuses `xfail`). None is filed yet:

- `_HolderTail.refresh` answers EIO with the tail it last read. `_gone_holders`' re-read then refunds a
  holder that released (3 refunded, 0 lost), and `_close_holders_of` leaves paid holders for the audit
  to pay again (4 refunded, 2 lost). Kept out by `Harness.unfaulted`.
- A sandbox that starts and exits between one poll's `_scan_decisions` and `_scan_done` is granted the
  vault after its exit: 3 tokens stranded, then booked as surplus at stop. Kept out by `exit_undecided`.
- An element's second sandbox is never drained: `_exit_once` takes one `.done` per element. Kept out by `rerun_proxied`.
- Not pinned: `_scan_decisions` counts a half-written last row as read, so its element never runs.

Deviation (the blind verifier): Required Fix said 48 reproductions; the Decision narrowed it to 16 (5 to
UX-1512, 1 to UX-1511, 26 not interleavings). The Shape header reads mechanical while the Decomposition
says judgement. The tracks wrote ~1,100 lines at f0d93f84e against ~580 estimated, ~1,440 with these fixes.

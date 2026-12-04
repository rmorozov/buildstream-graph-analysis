# UX-1640: the harness injects no interrupt, truncate or rotation and reads no report reader, so six breaker finds replay nowhere

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-1510` | **Found by:** the round-185 lane 6 thread, reading the harness against the breaker finds filed since round 182 (UX-1533..1566) | **Serves:** R4, R5 | **Topic:** guards | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** test_the_pool_never_holds_more_than_its_ceiling.py · test_each_breaker_find_replays_under_the_harness.py

## Motivation

`UX-1510`'s harness pauses the pool's actors at 15 syscall sites and injects EIO, ENOSPC, EINTR, EAGAIN, a short
write and a join timeout. Of the breaker and verifier finds filed since, it pins `UX-1533` and `UX-1534` and reaches
none of these:

| row | what the breaker did | why the harness cannot |
|---|---|---|
| `UX-1558` | SIGINT inside `Broker.stop` | no fault raises `KeyboardInterrupt`; `PoolShutdown._step` catches `Exception` only |
| `UX-1535` | a second SIGINT inside `PoolShutdown.close` | same; its pin is a hand test outside the harness |
| `UX-1545` | truncate the decisions file, regrow it past the old offset | no fault changes a file's identity or length |
| `UX-1555` | append or rotate the ledger between the report's two passes | the harness never runs a report reader |
| `UX-1552` | a reused pid in one sandbox | `_HolderTail` and `summarize_jobserver_holds` are never compared |
| `UX-1544` | a dead host wrapper's `('c', n)` tokens | seeds 94, 1133, 1717, 2056 were red before round 184 and are not at head: the park points moved, no schedule pins it |

## Required Fix

Tests only; no production line. Add to `tests/jobserver_harness.py`:

1. an `interrupt` fault: at a paused site, the parked actor raises `KeyboardInterrupt` instead of the call. Allowed only
   on the thread running `stop`/`close`, which is where a real SIGINT lands.
2. file faults at the ledger and decisions sites: `truncate` (length to 0, same inode), `regrow` (rows appended past
   the reader's offset after a truncate) and `rotate` (rename away, a new file at the path).
3. a report check at quiescence: `summarize_jobserver_holds` over the ledger the walk wrote agrees with `_HolderTail`
   and with the harness's own held set, per sandbox key.

Each of the six rows above becomes a named schedule in a new
`tests/unit/test_each_breaker_find_replays_under_the_harness.py`, pinned the way `UX-1533` is: the test expects the
harness's `Violation` naming the defect, and its assert message says to flip the pin when that row is fixed. The
walk takes the new faults at a seeded rate, with each still-open defect kept out by name, as `UX-1510` did.

## Out of Scope

Fixing any of the six rows (lanes 1-3 own them). The tracer's `copy_out` (`UX-1537`). A real shell or the compiled
client under the scheduler (`UX-1512`). A new defect the new faults find is filed as its own row (UX-1641..1649).

## Acceptance Test

The six schedules each raise the harness's `Violation` on main at `096c0fd03`. Mutations, each must redden: make the
interrupt fault a no-op (the `UX-1558` schedule passes - red); make `truncate` keep the length (the `UX-1545`
schedule passes - red); drop the report check (the `UX-1552` schedule passes - red). The walk stays green over seeds
0-19 at the tier, and over 0-999 by hand, with the new faults on.

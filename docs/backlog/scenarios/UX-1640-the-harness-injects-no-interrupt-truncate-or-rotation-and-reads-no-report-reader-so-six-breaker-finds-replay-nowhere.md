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

## Outcome

### The gap, measured

```text
$ git show 4e90d211f:tests/jobserver_harness.py | grep -cE "KeyboardInterrupt|truncate|rotate|summarize_jobserver_holds"
0          # no interrupt, no file fault, no report reader: none of the six rows has a schedule to replay in
$ python3 old/72a6d6d18 walk seed 94 (scratch tree, the walk's books at the failure)
a controller final row names 0 of a 6 shortfall    # ('c', 0): pid 5 in sandbox 3002/4026532002 acquired 3 and died;
                                                   # n.bst's sandbox reused 3002 + the ns, its pid 5 acquired 1, released
```

Seeds 94 (72a6d6d18), 1133 and 1717 (6e27c8abf) are all that shape: a vault-bound sandbox holder (`('c', n)`) whose
(pid, inv, pidns) the next sandbox's first wrapper reuses whole - `UX-1534`'s window, which `test_1534_*` pins under
the broker. No host wrapper is involved; 2056 is green at 72a6d6d18. So `UX-1544` has no schedule of its own here.

### The close, measured

```text
$ python3 -m pytest -q tests/unit/test_each_breaker_find_replays_under_the_harness.py     # at 096c0fd03's tools/
10 passed    # each pin meets its Violation:
UX-1558  a controller final row defers its verdict to the broker's final row, which never comes: no broker final
         row, no broker-stop error row
UX-1535  fds [3, 4, 5, 6, 7] never closed                         (a second interrupt in close's `finally`)
UX-1535  controller runs on 2000 steps after close: no stop reached it   (a second one before the handler's set)
UX-1545  the broker's decisions read at offset 115 skipped 1 complete row(s), the first b.bst's
UX-1552  holder key (5, '3001', 'pid:[4026532001]') reads closed in the holder tail and 1 open in the holds summary
UX-1555  the holds report reads as no file its passes opened: peak_holders {'make': 2}, each pass's file alone
         [{'make': 1}, {'make': 1}]                                (rotated between the passes)
UX-1641  ... peak_holders {'make': 0}, each pass's file alone [{'make': 1}, {}]   (the second pass's open fails)
UX-1642  a controller final row names 0 of a 2 shortfall           (truncate, rotate: the tail starts over)
$ python3 -m tests.jobserver_harness 0 1000   (4 processes, the walk with every new fault on)
0 red of 1000
$ stats over seeds 0-199: stop interrupted 78 (86 interrupts, 8 seeds two), close interrupted 60, report ran 106,
  1118 report checks, 16 regrows; a sandbox's reaped pid is handed out again in it (new: `Sandbox.reaped`)
```

Each still-open row is kept out of the walk by id (`Harness.kept_out`); released alone over seeds 0-999 it reddens
`UX-1535` 9, `UX-1552` 1, `UX-1555` 32, `UX-1641` 11, `UX-1642` 9; over 0-299 `UX-1545` 16, `UX-1558` 89. The walk file
reads 6.60 / 6.63 / 6.09 s against 4.78 / 4.96 / 5.06 s at its base on one host (MEDIUM); the site walk needs 41 seeds.
The new file reads 0.35 s (small, unlisted). `dev_touching.py --base 4e90d211f`: 60 files, 3321 passed, 4 skipped.

### Mutations (pins red of 10; reverted from a copy, `git diff --stat -- tools` empty after)

| # | mutation | red | message |
|---|---|---|---|
| A1 | the interrupt fault a no-op | 1558, 1535 x2 | `UX-1558 fixed? Its schedule passes: flip this pin` |
| A2 | `truncate` keeps the length | 1545, 1642[truncate] | `UX-1545 fixed? ...` |
| A3 | `report_check` returns at once | 1552 | `UX-1552 fixed? ...` |
| P1 | `rotate` a no-op | 1555, 1642[rotate] | `UX-1555 fixed? ...` |
| P2 | the report's two-pass judgement dropped | 1555, 1641 | `UX-1641 fixed? ...` |
| P3 | `_judge_final`'s shortfall rule dropped | 1642 x2 | `UX-1642 fixed? ...` |
| P4 | close's run-out dropped | 1535 (stop) | another Violation: the books end with no verdict and no reason |
| P5 | a kept-out id with no pin (`UX-1649`) | the registry test | a row kept out of the walk needs the schedule that replays it |
| F1 | fix-shaped: `_step` catches `BaseException` | 1558 | flips; 1535 (stop): its first interrupt is swallowed, `1 == 2` |
| F2 | fix-shaped: `_read_rows` restarts at 0 past the end | 1545 | flips |
| F3 | fix-shaped: a `closed` row closes every hold | 1552 | flips |
| F4 | fix-shaped: a replaced tail keeps its holders | 1642 x2 | flips |

F1-F4 mutate `tools/` in place, as each row's fix would: each pin fails for its defect's reason, not the harness's.

### Deviations

- `UX-1544`: not pinned - its seeds are `UX-1534`'s window (above); a second schedule would duplicate `test_1534_*`.
- Two defects outside the six, pinned and kept out: `UX-1641` (`iter_jsonl_rows` swallows a failed open, so a
  second pass reads every completed hold's peak as 0) and `UX-1642` (`_HolderTail` restarts on a truncated or rotated
  ledger and the final row reads `balanced: False` naming none of the holders it dropped). Both to be filed.
- A world change beyond the brief: a sandbox's reaped pid is reused in it, so the walk can reach `UX-1552`.
- `tests/tiers.py` untouched: the walk stays MEDIUM, and a comment edit there selects the whole suite (986 files).
- `PoolShutdown.close` runs on the test's thread, so an interrupt there calls the installed SIGINT handler; `stop`
  runs on a harness thread, where a fix's `signal.signal` would raise `ValueError` - a deferral fix must not need one.

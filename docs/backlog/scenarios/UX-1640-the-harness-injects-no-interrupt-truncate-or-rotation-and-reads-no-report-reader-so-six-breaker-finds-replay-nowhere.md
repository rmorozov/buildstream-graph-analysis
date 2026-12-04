# UX-1640: the harness injects no interrupt, truncate or rotation and reads no report reader, so six breaker finds replay nowhere

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-1510` | **Found by:** the round-191 lane 6 thread, reading the harness against the breaker finds filed since round 182 (UX-1533..1566) | **Serves:** R4, R5 | **Topic:** guards | **Area:** tools | **Shape:** bounded | **Reading:** container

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
0
$ git archive 72a6d6d18 tools tests | tar -x -C D; cd D; python3 -c '... walk(tmp, monkeypatch, 94)'
94 Violation a controller final row names 0 of a 6 shortfall
```

Seed 94's `('c', 0)` is a vault-bound sandbox holder whose (pid, inv, pidns) the next sandbox reuses whole:
`UX-1534`'s window, as lane 1 found. `UX-1544` gets no schedule of its own; `test_1534_*` pins it.

### The close, measured

```text
$ python3 -m pytest -q -p no:randomly <the pins file>; <the walk file>     (x3 each, at the breaker commit)
15 passed in 0.63 / 0.71 / 0.55s (each pin its own row's Violation); 95 passed in 5.14 / 5.74 / 5.69s (MEDIUM)
$ python3 -m tests.jobserver_harness A B --landed      (A-B = 0-250, 250-500, 500-750, 750-1000; summed)
0 red of 1000
stop interrupt=689, stop again=430, close interrupt=279, report=515, report check=5616, truncate ledger=445
decisions=375, regrow ledger=456 decisions=346, rotate ledger=461 decisions=335, create ledger=226 decisions=206
$ python3 -m tests.jobserver_harness 0 20 --landed     (the tier's seeds; the reach test asserts every kind >= 1)
0 red of 20     fewest: close interrupt=3, create decisions=5, rotate decisions=6, create ledger=6
```

Each keep-out is its row's own signature; released one at a time (`... A B --release UX-NNNN`, same four ranges):

| released | red of 1000 | message |
|---|---|---|
| `UX-1534` | 1 | seed 869: a controller final row names 1 of a 8 shortfall (in-sandbox pid reuse) |
| `UX-1535` | 10 | admission 6, controller 4: runs on 2000 steps after close: no stop reached it |
| `UX-1545` | 316 | the broker's decisions read at offset N skipped N complete row(s) |
| `UX-1552` | 1 | seed 869: holder key ... reads closed in the holder tail and 1 open in the holds summary |
| `UX-1555` | 31 | the holds report reads as no file its passes opened (pass generations differ) |
| `UX-1558` | 356 | 168 defers its verdict to the broker's final row; 188 the books end with no verdict |
| `UX-1641` | 13 | the holds report reads as no file its passes opened (a pass's open failed) |
| `UX-1642` | 37 | a controller (30) / broker (7) final row names N of an N shortfall: a tail that held it restarted |
| `UX-1643` | 14 | a controller (12) / broker (2) final row names N of an N shortfall: no tail ever read its acquire |

Fix-shaped walks (`tools/` mutated as the fix would, the row released, the same four ranges, reverted):
`UX-1558` (`_step` catches `BaseException`, writes its error row, re-raises) 0 red - a second interrupt on that
row is `UX-1535`'s; `UX-1552` (a `closed` row closes every hold) 1 red, seed 869, the `release` end, which is the
pin's second case (walk seed 110's two acquires, one release); `UX-1642` (a restarted tail keeps its holders) 35 red,
21 `audit_leaks refunded N ... which lost N` - a restart loses releases as well as acquires, so its fix must
withhold the verdict, not keep the tail; seed 294 is `test_1642_a_release_row_a_truncate_took_is_never_refunded`.
The breaker's withholding tail: 0 red with `UX-1642` released; releasing `UX-1643` too reddens seeds 974 and 989.

### Mutations (pins + walk file, `pytest -q -p no:randomly` on both, then `jobserver_harness 0 20`; reverted from a copy, `git diff --stat -- tools` empty after)

| mutation | red | count |
|---|---|---|
| A1 the interrupt fault a no-op | 1558, 1535 x2 flip; the reach test | 4 failed, 106 passed |
| A2 `truncate` keeps the length | 1545 x2, 1642[truncate], 1643[truncate] flip | 4 failed, 106 passed |
| A3 `report_check` returns at once | 1552 x2 flip; the reach test | 3 failed, 107 passed |
| `rotate` a no-op | 1555, 1642[rotate], 1643[rotate] flip; the reach test | 4 failed, 106 passed |
| the report's two-pass judgement dropped | 1555, 1641 flip | 2 failed, 108 passed |
| `_judge_final`'s shortfall rule dropped | 1642 x2, 1643 x2 flip; 1533, 1534 | 6 failed, 104 passed |
| close's run-out dropped | 1535 (stop): another Violation; walk seed 13 fds | 3 failed, 107 passed |
| the interrupt-thread clause dropped | `test_an_interrupt_lands_only_on_the_thread_...` | 1 failed, 109 passed |
| a kept-out id with no pin (`UX-1649`) | the registry test | 1 failed, 109 passed |
| `UX-1643` kept out under `UX-1642`'s signature (`c.gen < now`) | 1643 x2 flip | 2 failed, 108 passed |
| the 1552 pin's reap dropped | 1552 x2: `Stall: pid 5 is still held in a.bst's pid namespace` | 2 failed, 108 passed |
| F1558 `_step` writes its row, re-raises | 1558 flips | 1 failed, 109 passed |
| F1545 `st_size < offset` restarts at 0 | 1545[at the read] flips; [between two polls] stays: no read sees it short | 2 failed, 108 passed |
| F1552 a `closed` row closes every hold | 1552[closed] flips; [release] stays | 1 failed, 109 passed |
| F1641 a failed pass withholds its peaks | 1641 flips | 7 failed, 103 passed |
| F1641' a failed pass reads 0, says unknown | 1641 stays a pin (peak 0 + unknown is red) | 6 failed, 104 passed |
| F1642 a restarted tail keeps its holders | 1642 x2 flip, 1643 stays; seed-294 guard; R5 guard | 7 failed, 103 passed |
| F1642' a restarted tail reads unknown | 1642 x2 flip, 1643 stays; a `UX-1528` recreated-empty test | 3 failed, 107 passed |
| R3 `_step` sets `_begun` only on success | walk 9 of 20: `admission told to stop 2 times` | 11 failed, 99 passed |
| R4 `_same_file` drops its `last_line` check | walk seed 4: `audit_leaks refunded 2 for ('c', 0), which lost 0` | 2 failed, 108 passed |
| R5 a missing ledger reads its last tail | `test_a_failed_re_read_...[rotate]`, 2 `UX-1528` deletion tests | 3 failed, 107 passed |

F1641 and F1641' also make `iter_jsonl_rows` raise for every caller, so the report raises in walk seeds 1, 7, 14, 18:
the extra reds are the crude mutation's, not the pin's. F1545's extra red is the site table meeting its new `fstat`.

World changes beyond the first round: a sandbox hands a reaped pid out again, never a held one (`Stall`; seed 869 is
`UX-1534`'s, now kept out); a stop that raised runs again, as `Pool._close` does, so R3 reddens.

# UX-1644: the harness interrupts only before a syscall, never after one completed, and faults no requests file, so a token held in a local when Ctrl-C lands and a truncated requests.jsonl go unreached

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1640` | **Found by:** the round-191 breaker on bfe589739 | **Serves:** R4, R5 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py`, `tests/unit/test_each_breaker_find_replays_under_the_harness.py`

## Motivation

`UX-1640`'s `interrupt` fault raises `KeyboardInterrupt` in place of the parked call. CPython also delivers it after a
read returned, with the byte consumed and the result lost. A blocked `os.read` on a pipe, a byte written and SIGINT
sent in the same instant, 400 trials on this host:

```text
399 KI; got=None; left in pipe=0
1 KI; got=b'+'; left in pipe=0          400 of 400: the byte consumed when the interrupt lands
```

The same schedule in the harness - one grant in a.bst's admission proxy, its shim killed, an interrupt at the stop's
read in `_drain_into_unsent` - is green with the harness's placement and red with the read first:

```text
interrupt before the read: CLOSE green
interrupt after the read:  books {'V': 2, 'P': 0, 'H': 0, 'U': 0, 'D': 0, 'O': 0, 'X': 0, 'MS': 0} sum to 2, pool 3
```

`file_fault` changes the ledger and decisions files only, so the admission broker's `requests.jsonl` is never
truncated; `UX-1645` is what a truncate there does.

## Decomposition

surfaces: `tests/jobserver_harness.py` (`_park`'s interrupt, `_world_step`'s file targets)
guards: the walk with each new placement on; a pin per still-open row it finds, kept out by that row's signature
gap: no interrupt after a completed syscall; no file fault on the requests file
track: bounded

## Required Fix

Tests only. An `interrupt-after` placement at the read and write sites (the call lands, then `KeyboardInterrupt`), and
`requests.jsonl` among the walk's file-fault targets. Each defect they reach is filed and pinned, kept out by its own
signature, as `UX-1640` did.

## Out of Scope

Fixing what the new faults find (`UX-1645` and any new row).

## Acceptance Test

Make the after-placement land before the call: a pin it reaches passes (red). Drop the requests file from the targets:
the reach test's `truncate requests` count is 0 (red). The walk stays green over seeds 0-19 at the tier and 0-999 by
hand.

## Outcome

`_fault` places half the stop's interrupts at a read or write after the call (`AFTER`): `_park` returns it, `_read`
and `_write` do the real call and its bookkeeping, then `_interrupt`. `requests.jsonl` joins the open-site pick,
the between-reads pick, `missing`/`create`, and `regrow` past the admission broker's `_requests_at.offset`. Found and
filed: `UX-1880` (admission's stop drain), `UX-1881` (the broker's), each pinned and kept out by its signature.

### The gap, measured

```text
$ python3 basesweep.py   # 973fd4d6's harness, seeds 0-999 (round-205 scratchpad agent-a7a8748cfecee1747)
0 red of 1000
close interrupt=276, create decisions=194, create ledger=217, regrow decisions=353, regrow ledger=421, report=515,
report check=5625, rotate decisions=320, rotate ledger=450, stop again=685, stop interrupt=1163, truncate
decisions=327, truncate ledger=414                       # no `requests` key, no `stop interrupt after`
```

### The close, measured

```text
$ python3 -m tests.jobserver_harness 0 1000 --landed
0 red of 1000
close interrupt=271, create decisions=141, create ledger=160, create requests=164, regrow decisions=288, regrow
ledger=338, regrow requests=235, report=515, report check=5633, rotate decisions=237, rotate ledger=345, rotate
requests=223, stop again=664, stop interrupt=925, stop interrupt after=211, truncate decisions=243, truncate
ledger=341, truncate requests=225
$ python3 -m tests.jobserver_harness 0 1000 --release UX-1880    # 15 red, each `books ... sum to`
$ python3 -m tests.jobserver_harness 0 1000 --release UX-1881    # 0 red; 1000-4000: 0 red of 3000
$ python3 -m pytest -n 2 -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py \
    tests/unit/test_each_breaker_find_replays_under_the_harness.py
196 passed in 61.24s
```

The seeds the pins name: `traces.py` (same scratchpad) hashes each walk's trace, line numbers cut - 2356
`4576a730e7`, 4808 `e89576ad64`, 4809 `6ced9a4a66` alike on 973fd4d6 and this commit; 2357 moves (an after-interrupt
at an empty drain read). With `UX-1650`'s booking reverted 2356 reds alike on both (`sum to 10, pool 9`) and 2357 is
green on 973fd4d6 already, so the move loses no replay; with `UX-1656`'s guard reverted 4808 reds alike (`_repay
refunded 1 for ('E', 'a.bst'), which lost 0`).

### Mutations

| mutation in `tests/jobserver_harness.py` | reddened | run |
|---|---|---|
| `_park` delivers `AFTER` before returning (the interrupt before the call) | `test_1880_...`, `test_1881_...`: "fixed? Its schedule passes" | 2 failed, 19 passed |
| requests dropped: `REQUESTS_P` 0, the open-site pick never matches | `test_the_walk_interleaves_and_faults_every_paused_site`: `truncate requests` and the other three never land | 1 failed |
| `_placed` without the `_send_home` exclusion | the walk, seeds 0-999 (not the tier): 332, 391, 888, 985 `sum to 11, pool 8` and alike | 4 red of 1000 |
| a truncate or rotate of requests books unread withdraw rows `unwithdrawn` | nothing: an erased row is never read, so `_readable` counts it already | 0 red of 1000 - removed |

Each reverted from the scratch copy; green after (21 passed; 1 passed).

**Deviations.** (1) The new draws come from `added_rng`, a second `Random` seeded per walk, not the main stream: a
seed none of them lands in replays step for step (seeds 2, 4, 9, 10, 11, 14, 15, 17, 19 of the tier hash alike).
(2) No after-interrupt inside `_send_home`: on the main thread `_signals_held` holds a real one past the booking,
and the harness's stop runs on another thread (row 3 above). (3) `_readable` reads a withdraw row by its text in
`read_rows`, not by its index against `_requests_read`: a truncate or rotate breaks the index (30 false reds of
1000, `admission proxy holds a token no shim will read`). (4) Each keep-out holds only a drain read whose fd holds
bytes, so the empty ones land (`stop interrupt after` 211, not 61). (5) The two rows are in `README.md`'s index, as
the brief directed.

**Review (round 205 verifier and breaker):** after-writes land rarely (0 of 12 write-site interrupts over seeds 0-999)
and, like the open-site requests route, survive their removal: `UX-1882`. A before-interrupt still lands inside
`_send_home`: `UX-1883`. A requests regrow carries fillers only: `UX-1884`.

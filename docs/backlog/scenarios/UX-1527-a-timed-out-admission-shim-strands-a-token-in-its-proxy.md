# UX-1527: a timed-out admission shim strands a token in an unread admission proxy

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-1510` | **Found by:** the round-182 UX-1510 implementer and its opus verifier | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py`

## Motivation

`_admitted_via_broker` returns False after 5 s and closes its fd, but the request stays in `AdmissionBroker._pending`.
A later tick writes a vault token into that element's admission proxy, which nobody reads until stop. Each timeout
narrows the pool by one: three timeouts reproduced vault 0 with proxies [1,1,1], and the next shim's fallback blocks
on an empty vault (a build hang). Reachable with opt-in admission plus `--plan` and a vault empty for 5 s or more.
The requests file and the admission FIFOs are off the protocol page (`docs/design/jobserver-protocol.md`, Version 1),
so no contract says what a shim may write there.

## Decomposition

surfaces: `AdmissionBroker._pending` and `_admitted_via_broker` in the jobserver package
guards: after a timeout no later tick writes into that request's proxy; a vault token is never stranded
gap: no test times out an admission request and ticks past the timeout
track: judgement; the architect names the invariant

## Required Fix

A timed-out request is withdrawn from `_pending` before its fd closes, so no later tick writes into its proxy; the
vault count after three timeouts equals the count before them.

## Out of Scope

The shutdown path's interrupts (`UX-1526`).

## Acceptance Test

Three timed-out admission requests leave the vault and the proxies with every token accounted for, and the next
shim's fallback does not block. Mutation: skip the withdrawal (red).

## Decision

Architect, 2026-12-02. The requests file and the admission FIFOs are off the protocol page; this row puts them on it.

```text
Route:     on timeout the shim appends {"event": "withdraw", element, pid, t} to requests.jsonl, reads its FIFO once
           non-blocking (a byte: admitted), then closes; _scan_requests, on a withdraw row, drops (element, pid) from
           _pending and drains that proxy into unsent before the tick's grants, logging `admission_withdrawn`; every
           earlier grant landed before that drain (one thread): each byte goes to the shim or the drain, exactly once
Rejected:  broker-side expiry by the request's age (a tick paused between its age test and its write grants after the
           shim's last read); a FIFO per request (protocol and mkfifo in the shim); ENXIO on a write-only open (an
           unread byte dies with the pipe: lost, not stranded)
Files:     tools/native_trace/bwrap_shim.py (_admitted_via_broker); tools/jobserver/pool.py (AdmissionBroker._scan_requests,
           tick); docs/design/jobserver-protocol.md (a "shim files" section: requests.jsonl rows, withdraw; the
           admission_withdrawn row; Version 2); tests/jobserver_harness.py; tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py
Guard:     test_three_timed_out_admission_requests_strand_no_token (three give-ups, a holder returns 3, tick: vault 3,
           proxies [0,0,0], three vault admits succeed); test_a_grant_after_the_shims_last_read_goes_home (grant parked
           at its write, shim withdraws and reads empty, grant lands, next tick: vault whole); the walk's fallback becomes
           Harness.give_up, and quiescence fails a token in a proxy whose withdraw row the broker has read
Mutation:  skip the withdrawal; drain only a request still pending (the race pin); the shim skips its last read - each red
Class:     product (R4; a build hang)
Invariant: every admission token is in the vault, an admission proxy with a live request, a sandbox, or unsent - never a
           proxy no shim will read; walk faults: ENOSPC on the withdraw append (one token stranded until stop's drain,
           allowed and counted), EIO on the drain read, a torn withdraw row
```

Estimate ~45 production + ~90 test lines; opus. Residual named: a shim of the same element still waiting loses a byte the
drain takes and falls back after 5 s - conserved, a delay.

## Outcome

### The gap, measured

```text
$ python3 gap_1527.py   # scratchpad; harness a/b/c.bst, ceiling 4: a host holder takes 3, three shims ask, tick,
                        # each times out, the holder gives 3 back, tick - at 700262582 (UX-1531)
vault 0 proxies [1, 1, 1]
vault admits [0, 0, 0]
$ python3 v1527/b.py    # review hold, scenario B: two shims of a.bst share its FIFO, pool 2, one token - at 32d39b220
B two shims: res={2: True, 1: False} ... withdrawn=[(1, 0)]      # pid 2 read pid 1's grant; the drain took 0
  both sandboxes done: {'vault': 1, 'proxies': {'a.bst': 1}, ...}  # pid 2's request granted later, never read (4/4)
```

### The close, measured

```text
$ python3 gap_1527.py   # each shim withdraws after its last read
vault 3 proxies [0, 0, 0]
vault admits [1, 1, 1]
$ python3 v1527/b.py    # review fix, three runs (the steal raced in two)
B two shims: res={2: True, 1: False} ... withdrawn=[(1, 0)]
  both sandboxes done: {'vault': 2, 'proxies': {'a.bst': 0}, ...} total=2 pending=[]
$ python3 -m pytest -q <the pool, replay, protocol, fallback, broker-ranking, fd, stop-order and token files>
2063 passed in 20.49s
$ python3 walk300.py 300   # scratchpad: the committed walk, seeds 0-299, a.bst and b.bst each with a twin shim
seeds 300 failed 0    # 553 withdraw rows read, 237 tokens drained by a withdraw
```

Review fix (scenario B): the token is one per element, not per shim, so the broker keeps it per element.
Invariant: per element, tokens put in its admission FIFO and not drained (`_sent`) never exceed its
requests no `withdraw` closed (`_asked`). The shim reads once *before* its `withdraw` row and writes none
when that read admits it, so a `withdraw` is a request that reads no more; a shim whose request row the disk
refused does not wait. A `withdraw` drops its own pending request; `_trim_pending` keeps an element's pending
requests within `_asked - _sent` (the latest go: a sibling read the token one waited for); a withdraw drains
the surplus token - never the whole FIFO. Rejected: a FIFO per request
(mkfifo in the shim, a per-request fd in the broker, the harness's proxy model rebuilt).
`docs/design/jobserver-protocol.md` stays Version 2: "The shim files" and the invariant say so.

The harness: `Harness(twins=...)` gives an element a second shim (`<element>#2`, admission only - the
broker never hears of it, UX-1530's second sandbox); `give_up` is the last read, `withdraw` the row. At
quiescence an element's FIFO may hold one token per shim with its request open, per withdraw row unread or
undrained, and per request no withdraw row closes (ENOSPC, or killed waiting): more is a `Violation`.

Second review (the integrator's walk, seeds 0-2999 at 35f326dc8): seeds 837 1086 2153 2218 2302 2426 2526
2553 2823 left a token in a twin's FIFO. A twin read the token granted after its sibling's last read before the
broker read its own request; the withdraw and that request met in one scan, the surplus was absorbed, and the
request was granted again. `e076c2a4c` capped the grant at `_asked`; the third review found that served request
left in `_pending` (a later grant logged under its pid, the vault reread each tick): `_trim_pending` replaces the cap.

```text
$ python3 walkrange.py 0 3000   # scratchpad; seeds 0-2999, 300 steps, with UX-1532's
seeds 0-2999: 37 failed   # each "judged nothing": every final row refused ENOSPC, the same 37 at 35f326dc8; no Violation
```

### Mutations verified red and reverted

| # | mutation | red | count |
|---|---|---|---|
| M1 | skip the withdrawal (`_scan_requests` neither drops nor drains) | both harness tests, 16 walk seeds, the site and replay tests | 19 failed, 21 passed |
| M2 | drain only a request still pending | `..._goes_home`, walk seeds 7 and 17, the site test | 4 failed, 36 passed |
| M3 | the shim skips its last read (`return False`) | `test_a_timed_out_shim_withdraws_then_takes_a_grant_that_landed` | 1 failed, 39 passed |
| M4 | the shim writes no withdraw row | the same test | 1 failed, 39 passed |
| H | the harness's proxy bound off (`> 99`), under M1 / M2 | M1: walk seeds 0 red, 3 failed; M2: 1 failed | the walk's red is the bound's |

M1-M4 over the pool and fallback files (40 tests), at 32d39b220; N, T and W over those and the replay file:

| # | mutation | red | count |
|---|---|---|---|
| N1 | `_withdraw` closes nothing | 16 walk seeds, all four withdraw tests, the site and replay tests | 22 failed, 40 passed |
| N2 | close only its own pending request (32d39b220's) | `test_a_grant_a_sibling_shim_read_leaves_no_request_open_...`, on the harness's `Violation`; `walk300.py`: seeds 92 151 213 241 | 1 failed, 61 passed |
| N3 | drain the whole FIFO | `test_a_withdraw_drains_its_elements_surplus_...`, the site test | 2 failed, 60 passed |
| N4 | the shim skips its last read | `test_a_timed_out_shim_takes_a_grant_that_landed_and_writes_no_withdraw` | 1 failed, 61 passed |
| N5 | the shim writes `withdraw` though its last read admitted it | the same test | 1 failed, 61 passed |
| N6 | the shim waits with no request row | `test_a_shim_whose_request_row_is_refused_does_not_wait_on_the_fifo` | 1 failed, 61 passed |
| N7 | the shim writes no withdraw row | `..._writes_no_withdraw` | 1 failed, 61 passed |
| H2 | the harness's proxy bound off, under N2 | the sibling test, on its `_pending` assertion now | 1 failed, 61 passed |
| T1 | no `_trim_pending` | the seed-837 and sibling tests, on the harness's `Violation` | 2 failed, 67 passed |
| T2 | the trim keeps one request more (`>= 0`) | the same two | 2 failed, 67 passed |
| W1 | a withdraw leaves its own request pending | `test_a_grant_names_a_request_still_waiting_not_a_withdrawn_one` | 1 failed, 69 passed |

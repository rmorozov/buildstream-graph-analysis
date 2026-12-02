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
```

### The close, measured

```text
$ python3 gap_1527.py   # this commit: each shim withdraws and reads once
vault 3 proxies [0, 0, 0]
vault admits [1, 1, 1]
$ python3 -m pytest -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py -k "strand or goes_home or withdraws"
3 passed, 33 deselected in 0.99s
$ python3 -m pytest -n 2 -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py \
    tests/unit/test_each_review_reproduction_replays_under_the_harness.py \
    tests/unit/test_the_protocol_names_every_row_kind.py tests/unit/test_admission_falls_back_when_the_broker_is_gone.py
74 passed in 5.26s
$ python3 walk300.py 300   # scratchpad: the committed walk, seeds 0-299
seeds 300 failed 0
{'torn requests.jsonl': 202, 'withdraw rows read': 795, 'lost withdraws': 37, 'admission_withdrawn rows': 753,
 'tokens drained by a withdraw': 180, 'torn decisions.jsonl': 98}
```

The walk's fallback is `Harness.give_up` (the withdraw row: lost to ENOSPC at `FAULT_P`, torn at `TORN_P`)
then `last_read`; a shim that fell back blocks on the vault only. At quiescence an admission proxy may hold
one token for a shim still to read it, one per withdraw row the broker has not drained for, and one per
request no withdraw row closes (ENOSPC, or killed while waiting at the build's end): more is a `Violation`.
`docs/design/jobserver-protocol.md` is Version 2: `withdraw`, `admission_withdrawn`, "The shim files".

Residual, the Decision's: the drain takes the element's whole FIFO, so a second shim of the same element
still waiting loses a byte meant for it and falls back after 5 s - conserved, a delay; the harness runs one
shim per element and does not reach it.

### Mutations verified red and reverted

| # | mutation | red | count |
|---|---|---|---|
| M1 | skip the withdrawal (`_scan_requests` neither drops nor drains) | both harness tests, 16 walk seeds, the site and replay tests | 19 failed, 21 passed |
| M2 | drain only a request still pending | `..._goes_home`, walk seeds 7 and 17, the site test | 4 failed, 36 passed |
| M3 | the shim skips its last read (`return False`) | `test_a_timed_out_shim_withdraws_then_takes_a_grant_that_landed` | 1 failed, 39 passed |
| M4 | the shim writes no withdraw row | the same test | 1 failed, 39 passed |
| H | the harness's proxy bound off (`> 99`), under M1 / M2 | M1: walk seeds 0 red, 3 failed; M2: 1 failed | the walk's red is the bound's |

Run over the pool test file and `test_admission_falls_back_when_the_broker_is_gone.py` (40 tests).

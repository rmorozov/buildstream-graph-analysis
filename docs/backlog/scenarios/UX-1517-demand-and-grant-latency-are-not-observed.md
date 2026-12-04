# UX-1517: demand and grant latency are not observed, so starvation cannot be told from an idle pool

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_held_off_client_reads_back_its_wait.py

## Motivation

`vault_empty_s` is an endpoint estimate from the vault's readable count at each tick
(`UX-1463`); Ruslan's review measured 0.98 s empty where it read 0. No client records how long
it waited, and broker grant latency is assumed to be at most one 250 ms tick, never measured.
A FIFO promises no order, so starvation is a stat, not a guarantee.

## Decomposition

surfaces: the client's ledger row (`UX-1512`); `tools/jobserver/ledger.py`
guards: a scripted wait with a known length
gap: the clock - one monotonic source across sandboxes
track: bounded

## Required Fix

Clients record wait start and grant time; the report publishes wait p50/p95/max per element
and broker grant latency, and stops calling any of them a bound.

## Out of Scope

Ordering grants. The waits of a native `make` or `ninja` on the FIFO (`hook.c` timing `read()` in every
process): the owner's answer to the Decision's open question was wrapped now, native later.

## Acceptance Test

A client held off for a known time reads back that wait. Mutation: record the grant time
as the wait start (red).

## Decision

Architect, 2026-12-02. Premise correction: the wrappers never wait - their acquire is a non-blocking probe with a 50 ms budget (`_common.sh:256-270`); the broker ticks at 100 ms (`pool.py:71`), the controller at 250 ms; make and ninja wait on the FIFO themselves, unrecorded.

```text
Route:     the UX-1512 helper's acquire row carries `want`, `got`, `wait_s` (CLOCK_MONOTONIC, first poll to last byte
           or deadline); Broker.tick logs per element `proxy_empty_s` (endpoint estimate); ledger.py publishes wait
           p50/p95/max and the short-acquire share (got < want) per element, and drops any wording calling a tick a bound
Rejected:  wall `t` differences; hook.c timing read() on the jobserver fd in every process (see the open question);
           per-sandbox clocks
Files:     tools/native_trace/token.c; tools/jobserver/pool.py (Broker.tick); tools/jobserver/ledger.py;
           docs/design/jobserver-protocol.md; tests/unit/test_a_held_off_client_reads_back_its_wait.py (new)
Guard:     tests/unit/test_a_held_off_client_reads_back_its_wait.py - 300 ms deadline, vault refilled at 200 ms: wait
           200 ms +- one poll, got == want; no refill: wait == deadline, got 0
Mutation:  record the grant time as the wait start; wait from wall `t` under a scripted clock step
Class:     product (R4)
Invariant: none new; UX-1512's single O_APPEND write holds
```

Open question for Ruslan: measure the wrapped tools' shortfall (the helper) or native make/ninja waits (hook.c in every process)? Estimate ~220 lines, opus. After UX-1512 and the UX-1514/1515 track.

## Outcome (round 184, 2026-12-03)

### The gap, measured

At `9c9821966`, the base `token.c` built static, an empty FIFO vault, 3 tokens written 0.2 s after the helper is
seen asleep in `poll` (`/proc/<pid>/syscall`), `--cap 3 --budget-ms 300`:

```text
held 0.2019  {'event': 'acquire', 'tool': 'cc', 'pid': 3054, 'tokens': 3, 't': 1796282617.1897264, 'inv': '',
              'pidns': 'pid:[4026531836]', 'element': 'e.bst'}
$ git show 9c9821966:tools/jobserver/ledger.py | grep -c "wait_s\|proxy_empty"
0
```

The row says what was read, never how long it took or what was asked; the report has no wait and the broker
no per-element reading.

### The close, measured

`take()` stamps CLOCK_MONOTONIC at entry and after each read (or at the deadline); the `acquire` row carries
`want` (`--cap`), `got`, `wait_s`. A relay stamps the first 10 ms step that found its pipe dry and took nothing,
reset when a token comes back into the pipe; its parent `acquire` (want 1, got 1) carries the time to the step
that read the parent token. That is refill latency, not a client's wait (verifier: a `sleep` child that never
asks reads 0.254 s), so `jobserver_waits.by_element[e]` publishes `waits` (clients) and `refill` (rows with a
`subpool`) apart, each p50/p95/max/short_share. `Broker._sample_proxies` after each tick's grants adds an
interval to `proxy_empty_s[element]` when the proxy read empty at both ends; the broker's `final` row and
`jobserver_pool.token_seconds` carry it. Same fixture, this tree, three runs each:

```text
run   refill@200 ms, deadline 300   held 0.2014 0.2015 0.2014   want 3 got 3   wait_s 0.2018 0.2016 0.2019
run   no refill, deadline 300                                   want 3 got 0   wait_s 0.3004 0.3003 0.3004
relay refill@200 ms (ceiling, N=2)  held 0.2020 0.2002 0.2012   want 1 got 1   wait_s 0.2053 0.2039 0.2020
$ python3 -m pytest -n 1 -q tests/unit/test_a_held_off_client_reads_back_its_wait.py   # 24 passed
$ python3 -m pytest -n 1 -q $(python3 tools/dev_touching.py --base 9c9821966 --list)      # 138 files
1 failed, 4337 passed, 4 skipped in 757.66s  # full_fifo_is_waited_on: fails at 9c9821966 too, same order
```

`summarize_jobserver_waits` reads the ledger in one streamed pass, but its memory grows 8 B per measured acquire
(verifier: 5M acquires, 8.33 B each, 54.6 s); the hold-memory guard's ledger now carries waits and reads 17.07 B
a hold under its 20 B. A `SIGSTOP` inside the wait counts the stopped time (verifier: 0.554 s at a 300 ms
deadline), as CLOCK_MONOTONIC does; the protocol page says so. The torn-row guard's frame arithmetic now counts
the acquire's wait fields, which its release does not carry. The clock-step case builds `token.c` with
`-include` a header stepping each CLOCK_REALTIME read an hour past the last: release `t` - acquire `t` > 3000 s,
`wait_s` still within 0.05 s of the 0.2 s hold.

### Mutations

Each from a copy, restored, against the guard file (19 tests):

| mutation | reddened | run |
|---|---|---|
| `run`: grant time as the wait start | refill@200, clock step | 2 failed |
| relay: grant time as the wait start | relay refill, relay last dry | 2 failed |
| relay: no reset when a token comes back | relay last dry | 1 failed |
| wait from CLOCK_REALTIME (stepped build) | clock step | 1 failed |
| `run`: deadline not stamped | no refill | 1 failed |
| broker: no sample on the grant path / on the drained path | proxy_empty_s | 1 failed each |
| broker: empty at either end, not both | proxy_empty_s | 1 failed |
| `wait_s` any float or bool | malformed (bool, inf, nan), percentiles | 4 failed |
| negative wait / `_count(got)` / got past want / want 0 / got != tokens kept | malformed, percentiles | 2 failed each |
| element by pid map with `inv` set | pid map | 1 failed |
| relay rows counted as client waits | relay refill, percentiles | 2 failed |
| short counts `got <= want` | refill@200, percentiles | 2 failed |
| p95 index one low | percentiles | 1 failed |
| report drops `proxy_empty_s` | proxy_empty_s | 1 failed |
| protocol calls the proxy reading "at most one tick" | no bound | 1 failed |
| restored | | 19 passed |

The relay's reset at `held >= cap` (verifier's M4) is gone: `relay_step` calls `relay_take` only below N-1, or
borrowing below `cap`, so no mutation of it can change a run.

Breakers at `c8d26b125`, `157ff7313`: 8 commits, each guard red before it - int64 wait, gate age, `t`, PRId64;
a list pid; one holder rule for holds, waits, tokens; a refused relay row; a clock gone back, unmeasured.

### Deviation from the Required Fix

Native make/ninja waits are not recorded (owner: wrapped now, native later). Wait start and grant time are not
recorded apart: only `wait_s`, their CLOCK_MONOTONIC difference, since a monotonic instant means nothing off its
host and the row's wall `t` already places the grant. Grant latency is the broker's `proxy_empty_s` endpoint
estimate, not a per-grant latency.

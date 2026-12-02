# UX-1457: a short token write loses tokens the pool still counts

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-1453 | **Blocks:** — | **Found by:** the jobserver scenario doc, round two, 2026-12-01 | **Serves:** every `--jobserver` capture, every `--plan` grant | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_every_token_write_is_counted.py`

## Motivation

`tools/jobserver/pool.py` wrote tokens with 11 bare `os.write` calls in
7 functions and ignored every return value. The vault and the proxies
are non-blocking, so a write past the free room is short or raises
`EAGAIN`, and the caller counts the whole grant anyway:

```text
$ python3 -m pytest -q tests/unit/test_every_token_write_is_counted.py -k cannot_hold
E   AssertionError: granted counts only what the proxy took
E   assert 8000 == 4096
```

A proxy with one free page took 4,096 of an 8,000-token grant; the
broker recorded 8,000 granted and 3,904 tokens left the pool. A scripted
`EAGAIN` raised out of `PoolController.tick`, `Broker.tick`,
`note_done` and `AdmissionBroker.tick`, killing the thread that ran it.

## Decomposition

Input classes: a write that lands whole; a short write; `EAGAIN` on a
FIFO with room a moment later; `EAGAIN` on a FIFO that stays full;
`EINTR`. Sites: the seed, the controller's `+`, both audits, the grant,
the grant's remainder, the drain and the sandbox-exit refill, the
admission grant and its remainder.

## Required Fix

One `_put_tokens(fd, n)` in `tools/jobserver/pool.py`: resume from the
byte the last write stopped at, retry `EINTR`, wait on `POLLOUT` for
`EAGAIN` up to `_PUT_WAIT_S`, return the count that landed. Every site
counts that return, never `n`. No token leaves the pool without a row:
a partial refill's `leaked` row carries `shortfall` and the holder stays
owed the rest; a remainder the vault refuses is a `shortfall` row.

## Out of Scope

The wrappers' own token writes (`tools/native_trace/wrappers/`); the
ledger writes (UX-1458).

## Acceptance Test

`test_every_token_write_is_counted.py`: no `os.write` outside
`_put_tokens` (AST); each site under a writer that answers `EAGAIN`,
`EINTR` and half the bytes in turn lands every token once; a real FIFO
with one free page returns 4,096 of 5,000, a grant into it keeps the
vault plus `granted` at 8,000, and 10,000 owed by a dead holder land as
4,096 then 5,904 on all three refill paths; a full FIFO takes at most 3
write attempts over the wait. Mutation: `_put_tokens` without its
resume reddens the site tests.

## Outcome

## Outcome (round 180, 2026-12-01) — 🟢 Done

**Premise:** held — a real short write lost 3,904 of 8,000 tokens.

### The gap, measured

```text
$ cp <980a560d's pool.py> tools/jobserver/pool.py
$ python3 -m pytest -q tests/unit/test_every_token_write_is_counted.py
21 failed in 0.58s
```

The AST test named 11 sites; the scripted `EAGAIN` raised out of 6
site tests; the two audits skipped the refill (`[] == [3]`, `(0, 0) ==
(3, 3)`); a partial refill wrote `tokens: 10000` where 4,096 landed.
The verifier's holes, on this row's first fix: 5 failed, 16 passed - a
partial refill closed the holder with 5,904 unrecorded (`[(4096, None)]`
on all three paths), and both refused remainders wrote no row.

### After

```text
$ python3 -m pytest -q tests/unit/test_every_token_write_is_counted.py
21 passed in 0.85s
```

### Mutations verified red and reverted (13)

| # | mutation | reddened |
|---|---|---|
| A1 | one write, no resume (`return written + landed`) | 11 of 21 |
| A2 | `EAGAIN` re-raised | 19 of 21 |
| A3 | `EINTR` re-raised | 10 of 21 |
| A4 | resume from the start (`os.write(fd, data)`): a duplicated token | 5 of 21 |
| A5 | `Broker.tick` ignores the count `_put_tokens` returns | 1: the real-FIFO grant |
| A6 | the grant's remainder back on a bare `os.write` | 2: the AST test, the refused remainder |
| A7 | a `leaked` row's `shortfall` not carried as still owed | 3: the partial refill, every path |
| A8 | `audit_leaks` drops `shortfall` from its row | 1: the controller's partial refill |
| A9 | `Broker.tick`'s refused remainder writes no row | 1 |
| A10 | `AdmissionBroker.tick`'s refused remainder writes no row | 1 |
| A11 | `poller.poll` replaced by `pass` (a busy spin) | 1: the write-attempt count |
| G1 | `audit_leaks` records `n`, not the landed count | 1: the controller's partial refill |
| G2 | the controller's `+` ignores `_put_tokens`'s return | 1: the full-vault add |

Every run reverted to 21 passed.

### Deviation from the Required Fix

The first fix returned the landed count but lost the rest: a partial
refill closed its holder, and `Broker.tick`/`AdmissionBroker.tick`
dropped a refused remainder silently. Both now write the difference to
the ledger (`shortfall`), and the holder stays owed it. The brief counted
7 bare writes; the AST read 11, in 7 functions.

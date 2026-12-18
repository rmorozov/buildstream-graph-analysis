# UX-1460: a wrapper killed between its read and its trap loses the tokens it took

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1450 | **Blocks:** — | **Found by:** the jobserver scenario doc, round two, 2026-12-01 | **Serves:** every jobserver capture with a token-holding wrapper, cancelled while the link step starts | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_no_signal_or_fault_splits_a_token_from_its_row.py` (`UX-1512` retired the file this row added: its `dd` and `date` shims no longer run)

## Motivation

`bga_hold` read the pool with `dd` and only then armed `trap bga_release
EXIT` and the signal traps. A signal in that window kills the wrapper
by default and the bytes `dd` took go with it. A `dd` shim that has
written its three bytes and waits, SIGTERM to the wrapper under dash:

```text
$ python3 -m pytest -q tests/unit/test_a_wrapper_killed_mid_acquire_loses_no_token.py
98 failed, 2 passed in 102.14s
```

Armed first, the trap still ran after `out=$(...)` and before
`bga_held=${#out}`, so it paid back zero: the release has to count what
`dd` returned, not a variable set a statement later. `timeout` leaves
its own process group, so a group signal reaches `dd` only on a host
without `timeout`, where it kills `dd` between its read and its write.
And a signal between the `acquire` row and `bga_acquired=1` left an
`acquire` with no `release`, which the leak audit reads as a leak.

## Decomposition

Input classes: SIGTERM, SIGINT, SIGHUP; to the wrapper alone or to its group; `dd` before its read, holding the bytes unwritten, after its write, or the `acquire` row being written; `timeout` present or absent; dash or bash. Journey: `bga capture run --jobserver auto`, cancelled while a link starts.

## Required Fix

`tools/native_trace/wrappers/_common.sh`, `bga_hold`: arm the EXIT and
signal traps before the read; run the read with INT, TERM and HUP
ignored (an ignore survives `exec`), and `timeout -s KILL`, so the
budget still bounds a `dd` that ignores TERM; `bga_release` counts
`${#bga_out}`. Around the `acquire` row the signal traps only record the
signal and it is replayed after `bga_acquired=1`; a release that took
tokens before the row was written writes both rows, so the ledger holds
`acquire` then `release`, or nothing when nothing was taken.

## Out of Scope

A SIGKILL, which no trap sees (UX-852's audit). Returning the bytes
themselves rather than `+` (UX-1461). With no `timeout` on PATH a `dd`
that blocks defers a signal until it exits; a real `dd iflag=nonblock`
never blocks, and a fix needs a background `dd` and a `wait`. Measured:
a `dd` shim `exec sleep 5`, no `timeout`, SIGTERM at 0.5 s under dash:

```text
$ python3 defer.py
TERM at 0.5 s; wrapper died 4.5 s later, rc -15
```

## Acceptance Test

`tests/unit/test_a_wrapper_killed_mid_acquire_loses_no_token.py`: for each
of four `dd`/`date` shims, three signals, two targets, two shells and
`timeout` present or absent, the pool is back to its three tokens, the
tool never ran, the wrapper died of the signal, and the ledger reads
`acquire` then `release` naming three tokens (a group signal also kills
`date`, so its row may lose its timestamp and be skipped: then never an
`acquire` alone). A signal before anything was read writes no row. A `dd`
that ignores TERM and sleeps past a 300 ms budget ends the wrapper in
under 4 s.

## Outcome

## Outcome (round 180, 2026-12-01) — 🟢 Done

**Premise:** held — a shim past its write lost all three tokens.

### The gap and the close, measured

```text
$ python3 -m pytest -q -n 3 tests/unit/test_a_wrapper_killed_mid_acquire_loses_no_token.py
98 failed, 2 passed in 102.14s   # base _common.sh, 980a560d
100 passed in 42.45s             # after; the 16 wrapper files: 301 passed in 73.66s
```

### Mutations verified red and reverted (7)

| # | mutation | reddened |
|---|---|---|
| M1 | EXIT and signal traps armed after the read | 72 of 100 |
| M2 | `trap '' INT TERM HUP` dropped from the read | 12 (a group signal, no `timeout`: it calls `setpgid`) |
| M3 | `bga_release` counts `bga_held`, not what `dd` returned | 72 |
| M4 | the `bga_acquired` gate on the `release` row removed | 2 (a signal before anything was read) |
| M5 | `timeout -s KILL` back to `timeout` | 2 (the `dd` that ignores TERM itself) |
| M6 | the record-and-replay traps around the `acquire` row removed | 12 (the `ledger` shim, wrapper alone) |
| M7 | release no longer writes the `acquire` row it owes | 72 |

### Deviation from the Required Fix

The replayed signal and the two-row release, added so the ledger pairs.

### Review (2026-12-01): the budget killed a read that had taken tokens

Gap: `timeout -s KILL` wrapped the read; a `dd` slow to hand over its
bytes died holding them. Close: the budget kills a `count=0` probe and the
read is never under a kill timer; an expired probe means no read (tool on
`--threads=1`, FIFO at 3). Residual: a `dd` that answers the probe, then
blocks on the read, is unbounded. cli.md's `BGA_WRAPPER_ACQUIRE_MS` row
says it bounds the probe. `-k budget_that_expires`: 6 of 6 red on
30daecb5, 6 passed after; 366 across the wrapper files.

| mutation | reddened |
|---|---|
| the kill timer back on the read | 2 of 8 (`after-a-read`) |
| the read runs whatever the probe returned | 4 (`stalled-probe`, `every-call`) + the TERM `dd` |
| the probe runs with no `timeout` | 4 (`stalled-probe`, `every-call`) |
| the probe's `-s KILL` dropped (M5) | 2 (the TERM-ignoring `dd`) |

### Review (2026-12-01): a refused `release` row minted the refund

Gap: the bytes went back first and the `release` append's ENOSPC was
`|| :`, so the audit refunded the open `acquire`: FIFO 3 -> 6. Close:
the row lands first; a refused row keeps the bytes and fails the step (the
owner's card, 12:07Z), so the audit's refund is the only return. The audit
still refunds a dead holder's `acquire` with no `release`: safe only
because the bytes wait for the row. Residual: a SIGKILL between row and
bytes, or a refused byte write, loses them, never mints; the final row
reads `balanced: false`. 4 of 6 red on 30daecb5 (FIFO 6), 8 passed after.

| mutation | reddened |
|---|---|
| a refused `release` still returns the bytes | 4 of 8 (FIFO 6) |
| a refused `acquire` counted as logged | 2 (FIFO 0) |
| the kept-token exit takes the tool's 0 | 4 |
| controller, then broker, books a shortfall as balanced (`<=`) | 1 each (the lost bytes) |

### Review 2 (2026-12-01): no auditor, no withholding

Gap: `--jobserver-pool fixed`, no broker: a refused `release` withheld 3
tokens no audit would refund, FIFO 3 -> 0. Close: `_name_the_auditor` sets
`BST_TRACE_JOBSERVER_AUDITED=1` only for a broker or a self-auditing
controller, the shim carries it in; without it the wrapper pays the bytes
back. 8 of 17 red on 8a03c24b, 17 passed; the verifier's hold (the step
unguarded) 4 red at fcf69f7b, 22 passed, its two calls pinned by AST. The
58 wrapper/shim/tracer files at 7afd54a7: 880 passed, 29 skipped.

| mutation | reddened |
|---|---|
| the wrapper withholds with no auditor; never withholds | 2 of 17 (FIFO 0); 4 (FIFO 6) |
| a broker-owned controller counts; the shim never carries it | 1; 1 |
| hold: the env step `if True:`; its pop removed; bypassed at the call | 2; 2; 1 of 22 |

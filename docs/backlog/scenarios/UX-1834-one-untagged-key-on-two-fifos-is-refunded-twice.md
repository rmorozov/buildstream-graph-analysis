# UX-1834: one untagged key on two FIFOs is refunded twice

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1721` | **Found by:** the steward's deep breaker on PR 397 merged onto main `b05a49b2` (2026-12-06; pre-existing on main) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_proxy_token_is_refunded_once_by_the_fifo_it_left.py`

## Motivation

Two acquire rows under one unstamped host pid (a reused pid), one with the vault's `fifo` and one with e's: `_fifo_owner` sees two owners and returns None, so the audit refunds the whole group to the vault while e's exit refund pays the proxy token too. Vault 5 of pool 4 in vault-first (decisions and none) and proxy-first with decisions, 20/20 each; proxy-first without decisions is the one cell round 202 fixed (`/mnt/project-files/steward-breaker-2026-12-04/brk397/mixed_double.py`, finding 4).

## Decomposition

surfaces: `_fifo_owner`, `_untagged` and the audit in `tools/jobserver/broker.py`
guards: the four vault-first/proxy-first x decisions cells
gap: an untagged group is attributed whole, not per hold
track: judgement

## Required Fix

The audit attributes each hold of an untagged key by its own row's `fifo`, so the part e's exit paid is never refunded again.

## Out of Scope

A tagged key; a stamped pid.

## Acceptance Test

`mixed_double.py` reads vault 4 of pool 4 in all four cells. Mutation: attribute the group whole again (red).

## Decision

The architect's, 2026-12-11, on main a9a73860, v3 after breaker passes 1 and 2 (brk213: no High open). Prototype diffs: (/mnt/project-files/laneC-round-214/laneC-protoA-v3.diff, /mnt/project-files/laneC-round-214/laneC-protoBC-v3.diff).

```text
Route:     the audit walks each dead key's `of` scope in `_runs`: oldest first, one `_source` per run, a zero-token
           hold riding the run after it (else the one before); one row per leading run, so `audit._closing` and
           `ledger._Pairing` close the same holds with no new field. `settle(..., run)` closes the run and re-adds its
           unpaid rest `oldest=True`. `_untagged` closes an exiting element's leading runs. Old ledgers read unchanged.
Rejected:  a per-fifo closing scope (closing rows, `_Open`, `_closing`, `_Pairing`, `_closable` and the schema all
           change, for a key that exists only by unstamped pid reuse); a zero-token `closed` row (`_Pairing` never
           opens the hold and closes the next one, brk213 #7); the group refunded whole (today's double).
Files:     tools/jobserver/broker.py (`_runs`, `_untagged`, the audit loop); tools/jobserver/audit.py (`settle`
           287-302); tests/unit/test_a_proxy_token_is_refunded_once_by_the_fifo_it_left.py;
           docs/design/jobserver-protocol.md (`closed` from the audit)
Size:      160 (35 product)
Guard:     /mnt/project-files/steward-breaker-2026-12-04/brk397/mixed_double.py vault-first|proxy-first dec|nodec and /mnt/project-files/laneC-round-214/probe/restart_double.py, the same four: vault 4, surplus
           0. /mnt/project-files/laneC-round-214/rep/zero_pairing.py, /mnt/project-files/laneC-round-214/rep/zero_run.py running|exited and /mnt/project-files/laneC-round-214/rep/short_residual.py: the broker's tail, a fresh
           `_HolderTail` and `summarize_jobserver_holds` keep one set open - on a ledger that takes every row (ENOSPC
           is UX-2084).
Mutation:  one run per scope: mixed vault-first vault 5 (dec, nodec), proxy-first dec vault 3; a zero-token hold as its
           own run: zero_pairing summarize open 0 against the tails' [2]; the rest re-added behind: short_residual
           fresh tail open [(2, 1)] against the broker's [] (all measured).
Class:     product (R4)
Invariant: the lane's (UX-1832), and every closing row closes a leading run, so the three readers keep one set open.
Proof:     "which holds does this row close" -> its run, the oldest of its scope through its `seq`, covered by its
           `tokens`, read from the broker's own tail, which only the broker's thread changes.
Split:     track A, commit 4 of 4.
Question:  none
```

## Attacks

The lane's two design passes are in UX-1832's `## Attacks` (brk213, 2026-12-11). This row's: pass 1 #2, #6, #7, #11 (filed UX-2084); pass 2 P2-1; each answered in the Decision above or filed.

## Outcome (round 214, 2026-12-11) — 🟢 Done

**Premise:** held — one untagged key on a vault and a proxy fifo was refunded as one group (vault 5 of pool 4).

### The gap, measured

```text
$ python3 -I mixed_double.py|restart_double.py <main 7f9703678> DIR vault-first|proxy-first dec|nodec    # vault, pool 4
vault-first dec|nodec 5|5, proxy-first dec 5, proxy-first nodec 4 (both scripts alike)
$ python3 -I zero_pairing.py <main> DIR
broker-tail open seqs [2] | fresh _HolderTail [2] | summarize_jobserver_holds open 0
$ python3 -I short_residual.py <main> DIR              # RESULT2: vault of pool 12000
vault 21000
```

The group went home whole to one destination; a zero-token hold left the readers disagreeing on what is open.

### After

```text
$ python3 -I mixed_double.py|restart_double.py <head> DIR ...          # all eight cells
vault 4 surplus 0 (pool 4)
$ python3 -I zero_pairing.py <head> DIR
broker-tail open seqs [1, 2] | fresh _HolderTail [1, 2] | summarize_jobserver_holds open 1
$ python3 -I zero_run.py <head> DIR running|exited       # vault 4 of 4, surplus 0, the three readers [] and 0
$ python3 -I short_residual.py <head> DIR                # broker [] | fresh [] | summarize 0; vault 12000 of 12000
```

`Broker._runs` splits a scope into runs of one `_source`, a zero-token hold riding the run after it (else the one
before); the audit refunds or closes one row per leading run and `settle_run` re-adds an unpaid rest `oldest=True`,
so `audit._closing`, `ledger._Pairing` and a fresh `_HolderTail` close the same holds with no new field.

```text
$ nice -n 10 python3 -m tests.jobserver_harness 0 2000      # head, track A's four commits
0 red of 2000      # kept out by signature: UX-1820, UX-1880, UX-1881
$ python3 -m pytest -n 2 -q <141 touching files + the review replays>
4825 passed, 5 skipped
```

The walk is not evidence for this row until UX-1828 lands: `7f9703678` reads `0 red of 2000` too (same command,
172s).

Guard: 14 cells in the guard file (8 mixed/restart, 1 + 2 + 2 zero-token, 1 residual).

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| A1 | one run per scope (`_runs` returns the scope whole) | all 8 mixed/restart cells, `zero_token` x3, `unpaid_rest`, `foreign_run[reuse]`: 16 failed, 19 passed |
| A2 | a zero-token hold as its own run (`if False:` for `if not hold[1]`) | `zero_token_hold_is_closed_with_the_run`, `..blocks_nothing[running]`: 2 failed, 33 passed |
| A3 | the unpaid rest re-added behind (`oldest=True` dropped) | `test_the_unpaid_rest_of_a_partial_refund_stays_the_oldest_hold` (fresh tail [(2, 1)] vs broker []): 1 failed, 34 passed |
| A4 | the trailing zero rides nothing (`runs[-1][1].extend(zeros)` -> `pass`) | `..trailing_zero_token_hold_closes_with_the_run_before_it` x2 (one audit: broker [2], fresh [2], summarize 0): 2 failed, 35 passed |

On `7f9703678`'s tools the 12 cells read 8 failed, 4 passed (proxy-first nodec x2 and `blocks_nothing` x2 already held). `..blocks_nothing[exited]` stays green under A2: no mutation of mine reddens it.

### Attribution, measured

The headline Acceptance (the eight mixed/restart cells, vault 4) turns green at UX-1832's `70ff4ebe1`, not this
commit: `63eb2ae55`'s guard file reads 32 passed, 3 failed on `70ff4ebe1`'s tools. This row's own guards are the three
red there: `zero_token_hold_is_closed_with_the_run`, `..blocks_nothing[running]` (green on `7f9703678`, red from
`70ff4ebe1`), `unpaid_rest`.

### Deviation from the Required Fix

`settle_run` and the run walk landed in UX-1832's commit (its straddle and foreign-run cells need them); this
commit adds the zero-token rule, `oldest=True` and the cells. The Decision's `_untagged` closing of an exiting element's leading
runs came with UX-1835's `_runs`.

### Review fix (lane breaker, UX-1907)

The trailing-zero repro (`brk214/trailing_zero.py`) showed `settle_run` and `_closing` re-adding the unpaid rest from
the zero-token hold. Fixed: the rest keeps the FIFO its tokens left (`audit._real_last`). Conserved of 65536, before / after:
foreign 63632 -> 65536 (vault 0, proxy 57536); vault 65536 -> 65536 (rest was in the vault, now 0 / 57536); none 65536 both.
Guard `test_a_partial_refunds_rest_goes_to_the_fifo_its_tokens_left[foreign|vault]`. M1 `settle_run` re-adds `mine[-1]`,
M2 `_closing` re-adds `closed[-1]`: each 2 failed, 37 passed; both: the new cells 2 failed, 1 passed; restored 39 passed.

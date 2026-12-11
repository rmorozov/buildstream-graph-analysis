# UX-1834: one untagged key on two FIFOs is refunded twice

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1721` | **Found by:** the steward's deep breaker on PR 397 merged onto main `b05a49b2` (2026-12-06; pre-existing on main) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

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

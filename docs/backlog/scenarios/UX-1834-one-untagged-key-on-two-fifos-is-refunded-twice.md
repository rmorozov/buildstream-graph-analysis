# UX-1834: one untagged key on two FIFOs is refunded twice

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1721` | **Found by:** the steward's deep breaker on PR 397 merged onto main `b05a49b2` (2026-12-06; pre-existing on main) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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

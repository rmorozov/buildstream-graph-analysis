# UX-1832: a claim after a deferred exit refunds an untagged host holder twice

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-1721` | **Found by:** the steward's deep breaker on PR 397 merged onto main `b05a49b2` (2026-12-06; pre-existing on main) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

A dead untagged host-pid holder of e's proxy, absent from the raw log's pid map, is refunded twice when e's next sandbox claims the unclaimed token within one poll: `_claim` drops e from `_deferred`, the audit refunds the holder to the vault (`element` is None), and e's second exit refunds the claimed token again. Vault 5 against pool 4, 20/20 direct and through `Broker.poll`, head and main alike (`/mnt/project-files/steward-breaker-2026-12-04/brk397/claim_double.py`, finding 1).

## Decomposition

surfaces: `_claim`, `_deferred` and the leak audit in `tools/jobserver/broker.py`
guards: the claim within one poll, direct and through poll
gap: UX-1721's deferral does not cover a claim
track: judgement

## Required Fix

A claim keeps the exit's deferral until the holder it may have paid is closed, so one token is refunded once.

## Out of Scope

A tagged or pid-mapped holder (refunded into the proxy; balances already).

## Acceptance Test

`claim_double.py` reads vault 4 of pool 4 in both modes. Mutation: drop e from `_deferred` at the claim again (red).

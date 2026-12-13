# UX-2043: the leak audit pays a dead relay's rows while its make's `+` sub-makes still run on copies

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** breaker, round 213 lane B | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_minted_pools_books_hold_under_every_fault.py

## Motivation

The leak audit pays a dead relay's rows while its make's `+` sub-makes still run on copies: J1 reads 7 where the
pool holds 4. Also unguarded: a holder killed after acquire, and relay_main killed before its release.

## Decomposition

surfaces: the leak audit (tools/jobserver)
guards: chain and chain-wrap cells with a relay killed while its sub-makes run on copies
gap: the audit's rows for a dead relay are paid while its copies still hold tokens
track: judgement - breaker's finding, the architect shapes the fix

## Required Fix

The leak audit stops paying a dead relay's rows while its make's `+` sub-makes still run on copies. Each of: a
holder killed after acquire, and relay_main killed before release, is a cell.

## Out of Scope

Out of scope: the fold of the relay's rows (UX-1910).

## Acceptance Test

`python3 -m pytest tests/unit/test_a_minted_pools_books_hold_under_every_fault.py -k chain -q` passes with the two
new cells. Mutation: the audit pays the dead relay's rows again (red on J1 peak 7).

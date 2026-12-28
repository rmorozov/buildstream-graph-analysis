# UX-2050: the sandbox-sum rule peaks at 5 where 4 is true, and two sandboxes of one element share a key

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 213, lane B close brief | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `pool` · wrong-figure

**Guard:** tests/unit/test_overlapping_sandboxes_resolve_by_their_commands.py

## Motivation

`make -j8 & make -j8` peaks at 5 against 4, because each client carries an implicit token, and gets a sandbox row.
Two concurrent sandboxes of one element with no invocation id share a key and sum. Candidates approximate when pending
segments settle later.

## Decomposition

surfaces: the sandbox-sum rule (tools/native_trace)
guards: two concurrent `make -j8` clients; two sandboxes of one element with no invocation id
gap: the implicit token is counted per client
track: judgement

## Required Fix

Count the implicit token once per invocation, and key sandboxes that carry no invocation id apart.

## Out of Scope

Out of scope: the approximate candidates, which the report names as approximate.

## Acceptance Test

Two concurrent `make -j8` clients peak at 4. Mutation: the implicit token counted per client (peak 5, red).

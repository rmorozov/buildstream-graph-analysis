# UX-2222: the ledger never joins a bst-scheduler row to an element by pid

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-2213 | **Found by:** breaker on the MVP merged head a75507c63, 2026-12-15 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`tools/jobserver/ledger.py` joins rows with `inv ""` through `pid_to_element`, built from in-namespace pids, so bst's
host pid colliding with a sandbox pid credits bst's holds to that element: `by_element {"e3.bst": holds 3}` for an
element that held none (`FAKEBST_COLLIDE=3 run.sh`), copied into `plane2.json`.

## Decomposition

surfaces: `tools/jobserver/ledger.py` `_token_rows` and the hold pairing
guards: a bst-scheduler row whose pid equals a sandbox pid stays unmapped
gap: tool `bst-scheduler` is joined like a client
track: bounded: skip the pid join for tool `bst-scheduler`

## Required Fix

Rows of tool `bst-scheduler` never join `pid_to_element`.

## Out of Scope

By-element attribution of scheduler holds (deferred by `UX-2210`).

## Acceptance Test

A ledger with a bst-scheduler row whose pid equals a sandbox START pid reads no `by_element` entry for it
(container).

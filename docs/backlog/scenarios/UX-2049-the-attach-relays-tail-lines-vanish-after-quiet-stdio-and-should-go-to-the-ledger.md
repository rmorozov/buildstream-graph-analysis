# UX-2049: the attach relay's tail lines vanish after quiet_stdio and should go to the ledger

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 213, lane B close brief | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_an_attached_relay_feeds_a_pool_it_did_not_make.py

## Motivation

The attach relay's tail lines, `release row was refused; 1 token left to the leak audit` and `1 token could not be
written back`, vanish after `quiet_stdio`. The books are unaffected; the lines are lost.

## Decomposition

surfaces: the attach relay's tail (tools/jobserver)
guards: a relay tail cell with a refused release row
gap: the tail's lines have no sink after quiet_stdio
track: bounded

## Required Fix

Route the tail's lines to the ledger.

## Out of Scope

Out of scope: the books, which are right.

## Acceptance Test

A relay tail cell with a refused release row finds its line in the ledger. Mutation: the line routed to nowhere (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3767`](UX-3767-a-command-run-through-our-client-starts-ends-or-is-recorded-otherwise-than-without-it.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): `relay --attach`, ledger refused by RLIMIT_FSIZE; copies returned before stop (control) or in the tail.

```text
before_stop stderr: "the release row was refused; 1 token left to the leak audit"
in_tail: rc 1, stderr empty, no such line in the ledger
```

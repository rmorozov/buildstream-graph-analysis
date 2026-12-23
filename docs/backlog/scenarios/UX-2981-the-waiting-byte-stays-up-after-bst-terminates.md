# UX-2981: the waiting byte stays up after bst terminates

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 270's breaker, second sighting of its file and class (`UX-2414`), 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/jobserver/bst_scheduler.py` · ordering

**Guard:** none yet - `tests/unit/test_a_waiting_build_gets_the_relays_offers.py` is where it goes

## Motivation

After `terminate` with a build still running, `<gate>.waits` stays `1` until a token rests 50 ms or that build ends, though no build will
start. Relays hold back for nothing meanwhile; the rest clock of `UX-2760` ends it. Round 250 read the same file and class: a vault churned
by 0.01 s jobs lets a build past the floor now and then.

## Decomposition

surfaces: `Vault._tell` and its callers in `tools/jobserver/bst_scheduler.py`
inputs: a terminate with a build refused, one still running, no token at rest
gap: the byte is written by a harvest or a wake, and neither follows a terminate

## Required Fix

A scheduler that will start no more builds lowers the byte when it learns so.

## Out of Scope

A bst that dies without a word: `UX-2760`'s 10 s bound answers it.

## Acceptance Test

A scheduler terminated with one build refused and one running: the byte reads `0` before that build ends; a mutation that leaves it reddens it (container).

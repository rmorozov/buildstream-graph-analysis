# UX-1996: `test_the_leak_example_refunds_only_the_dead_holder` reds on CI with EAGAIN on `os.read` from the seed

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the merge steward | **Serves:** R4 | **Topic:** guards | **Area:** unassigned | **Shape:** judgement | **Reading:** runner: test

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`test_the_leak_example_refunds_only_the_dead_holder` (the `audits_the_dead_holder[1]` case) reds on CI with EAGAIN on `os.read` from the seed, and goes green on re-run. Sightings: #368 (UX-1591), #398, and the steward's round on 2026-12-06.

## Required Fix

Reproduce under load. Then either make the test wait on the condition it asserts, or name the race in the task file. Never skip the test.

## Out of Scope

Other load-sensitive tests.

## Acceptance Test

20 runs under `stress -c 4` (or 4 parallel `pytest -n 4` runs) give 0 failures, and the fix's mutation reds it.

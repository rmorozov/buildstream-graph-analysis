# UX-1997: main 0d2dbe09's 3.12 run reds on `test_adaptive_is_the_default…` once, then passes on re-run

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the merge steward, 2026-12-06 | **Serves:** R4 | **Topic:** guards | **Area:** unassigned | **Shape:** judgement | **Reading:** runner: test

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Main 0d2dbe09's test (3.12) went red on `test_adaptive_is_the_default…` once, and went green on re-run. Found by: the merge steward, 2026-12-06.

## Required Fix

Reproduce under load. Then either make the test wait on the condition it asserts, or name the race in the task file. Never skip the test.

## Out of Scope

Other load-sensitive tests.

## Acceptance Test

20 runs under `stress -c 4` (or 4 parallel `pytest -n 4` runs) give 0 failures, and the fix's mutation reds it.

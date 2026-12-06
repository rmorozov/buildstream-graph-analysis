# UX-1865: a reap END past `ROW_MAX` is dropped where the hook cuts its element

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker on #393 (`fb13c96b`, F3), 2026-12-05; round 204's own breaker (F6) | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`trace_reap` gives up when its line reaches 8192 bytes (element of ~8150 bytes) while the hook cuts the element
(`UX-1564`) and still writes its START, so an `_exit`ed child stays open. Not a regression: main has no reap END.

## Decomposition

surfaces: `trace_reap` in `tools/jobserver/client/token.c`
guards: an element at 8000, 8150 and 9000 bytes
track: judgement — cut to the hook's rule (`UX-1564`) or share one helper

## Required Fix

`trace_reap` cuts the element and invocation as the hook does, so its key matches the START's.

## Out of Scope

Element names of that length in practice.

## Acceptance Test

An 8150-byte element: the child closed by reap. Mutation: the cut removed (open).

# UX-1787: sharing processes race on the window's counters

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker on `5abfc2df` (`UX-1747`), 2026-12-05 (`/mnt/project-files/steward-breaker-2026-12-04/brk1747/REPORT.md`), pre-existing P3 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

Processes sharing one address space increment the window's counters without atomics, so concurrent openers lose counts: `selfrace` reads relative 7 of 8 in 3 of 300 runs (9 of 300 elsewhere), in every build and on main.

## Decomposition

surfaces: `tools/native_trace/hook.c` (`forked_unowned` and what it calls)
guards: none
gap: the window's counters are plain increments shared by concurrent processes
track: judgement

## Required Fix

Concurrent sharing openers' counts add up exactly.

## Out of Scope

Lost paths in the arena itself, if any.

## Acceptance Test

`selfrace "vm 1"` reads relative 8 of 8 in 300 of 300 runs. Mutation: one increment made plain again (red).

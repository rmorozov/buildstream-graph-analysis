# UX-3779: a pool that cannot start ends the capture before its build

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `pool` · stops

**Guard:** none — open, no guard named yet

## Motivation

A thread that the host refuses, and an inner capture that asks for the BuildStream patch a second time, each end the capture before any build. `UX-2650` settled the same question for the samplers: the build runs and the report says what is missing.

The lines that wait with it: `dev_lows.py --group pool stops`.

## Decomposition

surfaces: `tools/jobserver/controller.py`, `lifecycle.py`, `tools/jobserver/bst_patch.py`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Required Fix

Decide for each: the build runs without the pool and says so, or the refusal stays and names the way out before anything is emptied.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

`Thread.start` raising under `--jobserver`, and an inner `--bst-patch jobserver`: the build runs, or one sentence names the way out. Mutation: the guard round the start removed.

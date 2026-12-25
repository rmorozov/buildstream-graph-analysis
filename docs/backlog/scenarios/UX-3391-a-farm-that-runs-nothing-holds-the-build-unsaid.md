# UX-3391: a farm that takes compiles and runs none holds the build, and nothing says so

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** `UX-3275`, round 316, 2026-12-25 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A BuildGrid with no worker takes every action and queues it. Under `--jobserver-farm 24` 28 reccs then wait without end: no compile ran in the 120 s until
ctrl-C, 3 of 3, and bga printed no line about it ([grid.txt](../../audits/data/round-316-grid/grid.txt), `none`). It is the same for 600 s after a worker
is lost with BuildGrid's defaults (`lost-keep600`: 674 s against 72 s). recc's `RECC_REQUEST_TIMEOUT` bounds only the farm's first answer, which
says "queued".

## Decomposition

surfaces: `tools/jobserver/lender.py`, the capture's stderr, `docs/guides/jobserver.md`
inputs: no worker at all; a worker lost with every loan on it; a farm that is slow but alive; one long compile, which is no fault
guards: the lender's unit file; the arm `none` of `docs/audits/data/round-316-grid/grid.py`
gap: the lender sees loans open and none come back, which a very long compile looks like too, so it can say it and not act on it
track: judgement

## Required Fix

When loans are out and none has come back for a while, one line while the build runs: how many compiles wait, for how long, at which address, and
that the farm may have no worker. The report keeps the longest such wait. Nothing is killed.

## Out of Scope

Ending the wait: the farm's own queue limit does (the guide). A health check of the farm's workers before the build.

## Acceptance Test

The arm `none` prints the line once before its ctrl-C, and `loan` and one compile of 60 s beside others that return print none. A lender that never looks
reddens it.

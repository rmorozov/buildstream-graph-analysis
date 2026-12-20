# UX-2414: a breaker Low costs a task file, and Lows close while Highs rise

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the workflow review of 2026-12-19 and its advisor pass (Ruslan's thread "Review agentic workflow cost and speed"; doc https://claude.ai/artifact/4Tzjvg2kazhEvMBWofGuou) | **Serves:** the backlog overviews and the architect, who read every open row | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; `test_a_bookkeeping_finding_is_one_line.py` reads drifts, not a breaker's Lows

## Motivation

From `33722626` to `df15114ab` (2026-12-06 to 2026-12-19) 193 rows were filed and 113 closed; open went from 140 to 220.
Rows whose `Found by` names the breaker: 73 filed (7 High, 21 Medium, 45 Low), 47 still open; 95 of the 220 open rows
are breaker-found and 112 are Low. Open Highs rose from 17 to 23 while 35 Lows were closed (the advisor's reading), and
24 of the 140 rows open at the start were closed. Five backlog overviews were written in the window.

## Decomposition

surfaces: `.claude/agents/breaker.md`, the round document's shape, `docs/contributing/rules.md`, `tools/dev_close_task.py` (a parked state or view)
guards: a breaker report with a Low; a round plan that schedules a Low while a High in the same area is open
gap: every severity gets the same five-section file, and nothing orders the drain
track: judgement

## Required Fix

1. A breaker's Low is one line in the round document, promoted to a row on a second sighting.
2. The open Lows are parked out of the overviews' default reading.
3. A lane's plan takes an area's open Highs before its Lows, or says why not.

## Out of Scope

The breaker's High and Medium rows; its pass budget (`UX-1905`); closing the parked Lows.

## Acceptance Test

A breaker report carrying one High and two Lows yields one task file and two lines; a plan scheduling a Low over an
open High in its area reds; the count of rows filed per breaker pass is pasted for the round before and after.

# UX-3742: the page does not say who held a job slot or who waited for one

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the backlog overview of 2026-12-14; the triage of proposals never filed, 2026-12-26 (Ruslan's choice; round 324) | **Serves:** R1, R5 | **Topic:** viewer | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`plane2.json` carries `jobserver_holds` (seconds held, by tool and by element) and `jobserver_waits` (seconds waited, by element). Nothing reads them:
`docs/guides/jobserver.md` says that they "have no reader yet" and that "Neither is on the page yet". Who blocks a build on the shared pool is
answered only for a reader of the JSON.

## Decomposition

surfaces: the analysis that joins Plane 2, `bga/viewer/`, `docs/guides/jobserver.md`
inputs: no pool; a pool with no wait; `unreadable` and `unmeasured` sides; an element with holds still open
track: judgement: the element card, the jobserver chapter, or both

## Required Fix

The page and `bga analyze` name the elements that waited longest for a slot and the tools that held slots longest, with what was not measured said beside them.

## Out of Scope

New measurements in the token client, and advice drawn from the figures: the page shows what is already recorded first.

## Acceptance Test

On a jobserver capture with a planted long holder and a planted waiter both are named with their seconds; on a capture without a pool nothing is drawn; an unreadable side reads as unread, never as zero.

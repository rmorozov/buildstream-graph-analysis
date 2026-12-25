# UX-3392: the recc finding tells a farm user to turn the farm off

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** `UX-3180`'s design, 2026-12-25 | **Serves:** R4, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A compile that runs on a farm has no compiler under Plane 2. `bga/recc_findings.py` reads that as a wrong setup and says "Set RECC_CACHE_ONLY and
RECC_CACHE_UPLOAD_LOCAL_BUILD so recc compiles in the sandbox". Under `--jobserver-farm` (`UX-3182`) the compiles are sent away on purpose, and the
advice undoes it.

## Decomposition

surfaces: `bga/recc_findings.py`; what the report knows of the farm (`jobserver_pool.farm`)
inputs: a farm that lent for this element; a farm configured and an element that lent nothing; no farm; whole elements on a farm without the flag
gap: the finding reads the recc counters alone
track: bounded

## Required Fix

For an element whose compiles were lent, the finding says that they ran on the farm and that the element's CPU here lacks them, with no advice. In every
other case it is as today.

## Out of Scope

The CPU a farm spent: Plane 2 cannot see it.

## Acceptance Test

A report with `farm.lent` for the element has no "RECC_CACHE_ONLY" advice and says where the compiles ran; one without a farm is byte-identical to today's.

# UX-2714: an anonymized bundle's raw logs keep the real date every other member shifts away

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** lane E's real exports, round 253, 2026-12-22 | **Serves:** R5 | **Topic:** capture | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`UX-1066` keeps `ts=`, `wall=` and the wrapper's stamp in the raw logs verbatim, a stated deviation. On a real export
`build.log` opens with `bga-clocks start wall=1797967083...`, while `graph.json` and `plane2.json` of the same bundle start
at 2000-01-01. One line therefore dates the capture and gives the shift of every other member.

## Decomposition

surfaces: `bga/anonymize.py`'s log tokenizer, the review screen
input classes: `build.log`, `plane2.log.gz`, `capture-context.txt`
journey: `capture` -> `bundle --anonymize`
guards: no real instant in a decoded export, or the screen says so

## Required Fix

Decide with the owner: shift the logs' stamps by the same whole seconds, or say in the review screen that the date travels.

## Out of Scope

The deltas inside a log, which stay exact either way.

## Acceptance Test

No instant of the capture's real date is in a decoded export, or the review screen names the members that hold one.

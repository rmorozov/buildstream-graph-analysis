# UX-3701: `bga correlate` names no never-read dependency and does not say that the capture never looked

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the question test of 2026-12-25 (round 318) | **Serves:** R1 on a capture taken with `--no-trace-opens`, or a synthetic one | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_correlate.py

## Motivation

On a capture that recorded no opened files, `correlate` prints its rows and nothing about never-read dependencies: the same as where it looked and
found none. A model asked "which declared dependencies are never read" needed 17 to 26 commands
to find that a new capture is needed. `bga moves` already
says it (`bga/moves.py:178`).

## Decomposition

surfaces: `bga/correlate.py`, `bga/schemas.py` (`correlate/v2`, an optional key), `docs/guides/json-contracts.md`, `docs/guides/cli.md`
gap: "none found" and "not measured" read the same
track: bounded

## Required Fix

`correlate` says that never-read dependencies were not measured, why, and which command records them; JSON carries the reason as `reads_unmeasured`, `null` where the capture looked.

## Out of Scope

`analyze` and the page.

## Acceptance Test

A report without `declared_vs_used`, or with it unavailable, gives the line and the reason; one that looked gives neither. Dropping the reason reddens it.

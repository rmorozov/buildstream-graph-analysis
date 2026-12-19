# UX-2141: does grant order ever cost: a giant beside a wide non-critical sibling

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** UX-2016's Decision (round 217, 2026-12-11) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Guard:** none — open; a reading, its Acceptance Test names the arms

## Motivation

`UX-2016` found grant order cannot matter on examples/13: the giant is the only token client. Grant order costs only
where two token clients share a short pool and one of them is on the critical path. No fixture has that shape, so
`UX-2142` (ranked grants) has no reading to stand on.

## Decomposition

surfaces: a new `examples/21-grant-order` fixture (a giant plus a wide sibling off the critical path, both joined), a
`graviton_arms.sh` mode
guards: none; a reading
gap: no fixture has two token clients at builders > cores
track: judgement — the fixture's shape

## Required Fix

A fixture (`examples/21-grant-order`) and an arms mode (`graviton_arms.sh grant`) that read off, auto (with `UX-2140`),
auto with `BGA_ADMISSION=1` and auto with `--bst-patch jobserver` (the patch refuses admission, so it is its own arm;
under it the scheduler competes with the giant's make for every released token, so grant order is live there), 3
interleaved repeats each, with the giant's span, peak and effective width per arm.

## Out of Scope

Building ranked grants (`UX-2142`).

## Acceptance Test

The four arms pasted in the Outcome with the giant's width; a loss is a gap beyond the arms' own min-max spread.

## Outcome

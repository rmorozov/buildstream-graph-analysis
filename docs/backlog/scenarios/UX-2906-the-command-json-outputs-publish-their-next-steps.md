# UX-2906: the commands' JSON outputs publish their next steps

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-2900 | **Found by:** the agent-skills design review, 2026-12-23 (thread "Design agent skills for bga") | **Serves:** R1, R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

UX-2900 prints the next steps of `blast`, `whatif`, `correlate`, `sweep`, `floors` and `compare` in text only.
`analyze --format json` publishes `next_steps`; the other contracts do not, so a script or an agent reading JSON
gets no route.

## Decomposition

surfaces: the five contracts' schemas in `bga/schemas.py` and `docs/guides/json-contracts.md`
inputs: each command's `--format json` on the UX-2900 fixtures
journey: a script that follows the tool's own advice
gap: the advice exists only as text

## Required Fix

Each of the five JSON outputs carries an optional `next_steps` array of the UX-2900 step objects, the same list the
text prints.

## Out of Scope

The page.

## Acceptance Test

For each command, the JSON `next_steps` equals the steps the text prints; dropping the key from one producer reddens
its case.

# UX-2906: the commands' JSON outputs publish their next steps

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** UX-2900 | **Found by:** the agent-skills design review, 2026-12-23 (thread "Design agent skills for bga") | **Serves:** R1, R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_every_printed_next_step_runs.py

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

## Outcome (round 318, 2026-12-25)

**Premise:** held; `floors` was the sixth command.

**After:** `blast`, `whatif`, `correlate`, `sweep`, `floors` and `compare` publish `next_steps` in `analyze`'s shape, the list their text ends in. The page's
own server answers for `blast` and `whatif` carry it too, so they stay the command's bytes.

**Mutations** (`test_every_printed_next_step_runs.py`), the key dropped from one producer: compare 27 failed, whatif 12, blast 11, correlate 3, sweep 17,
floors 13. The server's two: 1 and 1.

**Deviation:** `argv` had a bound of 8 words in the schema, which `correlate`'s step over many edges broke (57 on `macro_micro`). It is declared as growing
with the edges now, and the guard reads the bound: 14 failed with the old one back.

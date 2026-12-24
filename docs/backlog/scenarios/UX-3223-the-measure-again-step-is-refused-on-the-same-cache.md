# UX-3223: `analyze`'s printed measure-again step is refused on the same cache

**Priority:** High | **Status:** 🔴 Not Started | **Found by:** the agent-skills outsider walk, 2026-12-24, main afdd942fc, examples/06 (/mnt/project-files/agent-skills-walk-2026-12-24/) | **Serves:** R1 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

After a cold capture, `snapshot` prints `Make the change, then capture it the same way — run it in <project>.` with
`bga snapshot -- bst build all.bst`. Run as printed on the same cache, the capture is incremental, and the auto-compare
says `Refusing to compare these runs (run_mode): baseline is a full run and candidate is a incremental run`. A printed
step that the next command refuses (stall, step 18; walk raw `snap2.txt` 589-600).

## Decomposition

surfaces: `_measure_again` / `_wrapper_command` in `bga/findings.py` (round 267 owns that file), `bga/next_steps.py`
inputs: a full analyzed run; an incremental one; a wrapper build
journey: R1 makes the fix and follows the step to measure it
gap: the step omits the fresh cache a full baseline needs

## Required Fix

When the analyzed run is full, the measure-again step captures with a fresh cache (`XDG_CACHE_HOME=$(mktemp -d)`) or says it must; an incremental run keeps the plain step.

## Out of Scope

Changing compare's run-mode refusal.

## Acceptance Test

A guard runs the printed step's capture class against a full baseline and asserts compare accepts the pair; dropping the fresh cache reddens it.

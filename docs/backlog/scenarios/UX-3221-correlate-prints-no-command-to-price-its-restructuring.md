# UX-3221: `correlate` prints no command to price its restructuring

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the agent-skills outsider walk, 2026-12-24, main afdd942fc, examples/06 (/mnt/project-files/agent-skills-walk-2026-12-24/) | **Serves:** R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`correlate`'s restructuring block names 18 never-read edges and an 18.0 s saving, but prints no command, and the edges
themselves appear only in `--format json` (`restructuring[0].edges`). Its `Next:` (UX-2903) prices only the top
element. The walker built the `--drop-edge` flags by hand from the JSON (stall, steps 8-12). The block's
sentence does not parse either: `declared build 18 edges among 8 elements were measured never-read`.

## Decomposition

surfaces: `correlate_steps` in `bga/next_steps.py`, the restructuring block in the correlate text
inputs: a restructuring of 1 edge, of many edges, none
journey: R1 checks the biggest saving before acting on it
gap: no runnable step for the restructuring

## Required Fix

When a restructuring is printed, `correlate`'s `Next:` carries `bga whatif RUN --drop-edge A:B ...` for its edges (or the text lists the edges), runnable as printed, and the
block's first sentence reads as English.

## Out of Scope

Deciding which edges are safe to drop (judgement; the walk's class c).

## Acceptance Test

On the macro_micro fixture, correlate's printed whatif step runs and its projection matches the restructuring's; the guard in `test_every_printed_next_step_runs.py` gains the case. Removing the step reddens it.

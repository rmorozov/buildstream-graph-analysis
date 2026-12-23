# UX-2854: a published page's commands name the capture host's paths

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A page or report made from a downloaded capture prints commands to copy such as `bga blast ... capture/run`, and paths
under `/home/runner/work/...`. Neither exists for the person who reads it, so "Copy command" copies a failure.

## Decomposition

surfaces: the page's and the report's command builder
inputs: a run in the reader's store, a downloaded one, an exported page
journey: reading someone else's capture; beside `UX-1680`
gap: the command is right only on the machine that made it

## Required Fix

Where the run's directory is not one this machine can open, the command shows a placeholder for it and says what to
put there. The export does the same.

## Out of Scope

Rewriting paths inside the capture.

## Acceptance Test

A page exported from a run and opened elsewhere has no command with the first machine's path; restoring the recorded
path reddens it.

# UX-3224: comparing with the earlier full run takes guessing

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the agent-skills outsider walk, 2026-12-24, main afdd942fc, examples/06 (/mnt/project-files/agent-skills-walk-2026-12-24/) | **Serves:** R1 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

After a full, an incremental and a second full capture, `snapshot`'s auto-compare picks the incremental run as `@prev`
and refuses (`snap3.txt` 621). The comparable full run is in the store, but no output names it. `bga compare
20261224T040905Z @last` then fails with `Error: baseline directory does not exist: 20261224T040905Z`, not saying the
stamp needs `@` (stall, steps 20-22).

## Decomposition

surfaces: snapshot's auto-compare pairing in `tools/bga_snapshot.py`, compare's argument resolution
inputs: a store of full, incremental, full; a bare stamp; `@stamp`
journey: R1 compares before and after
gap: the refusal does not name the run that would pair

## Required Fix

The run-mode refusal names the newest stored run of the candidate's mode as a `bga compare @<stamp> @last` step, and a bare stamp that matches a stored run either resolves or says to write `@<stamp>`.

## Out of Scope

Auto-pairing across run modes.

## Acceptance Test

With a store of full, incremental, full, the refusal prints a compare step that runs and pairs; `bga compare <bare stamp> @last` resolves or names `@`. Each mutation reddens its case.

# UX-3224: comparing with the earlier full run takes guessing

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the agent-skills outsider walk, 2026-12-24, main afdd942fc, examples/06 (/mnt/project-files/agent-skills-walk-2026-12-24/) | **Serves:** R1 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

After a full, an incremental and a second full capture, `snapshot`'s auto-compare picks the incremental run as `@prev`
and refuses (`snap3.txt` 621). The comparable full run is in the store; analyze's `Next:` names it, but the refusal, the last thing printed, does not. `bga compare
20261224T040905Z @last` then fails with `Error: baseline directory does not exist: 20261224T040905Z`, not saying the
stamp needs `@` (stall, steps 20-22).

## Decomposition

surfaces: snapshot's auto-compare pairing in `tools/bga_snapshot.py`, compare's argument resolution
inputs: a store of full, incremental, full; a bare stamp; `@stamp`
journey: R1 compares before and after
gap: the refusal does not name the run that would pair

## Required Fix

The run-mode refusal names the newest stored run of the candidate's mode as a `bga compare @<stamp> @last` step, and a bare stamp that matches a stored run either resolves or says to write `@<stamp>`.

## Decision

Files: bga/compare.py, bga/findings.py, bga/run_store.py, tests/unit/test_a_refused_pair_names_the_run_that_pairs.py
Guard: `tests/unit/test_a_refused_pair_names_the_run_that_pairs.py`
Mutation: return the newest run of any mode; include incomplete runs; drop the bare-stamp branch
Model: sonnet, high

- **Cause:** half confirmed; see the corrections at the top. `_run_mode_next_step` (`bga/compare.py:987`) never looks at the store. `run_store.resolve_member` returns a bare stamp untouched.
- **Route (refusal):** a helper in `findings.py`, `newest_run_of_mode(project, mode, before_stamp)`, skips runs with an `incomplete_reason`. `_pairable_baseline` and `_run_mode_next_step` both call it.
  - Found: `{stamp} is the newest earlier {mode} run and pairs with this one: bga compare @{stamp} @{candidate} — run it in {project}.` Use the candidate's own stamp, since it need not be `@last`.
  - None, incremental candidate: `the next incremental snapshot pairs with this one; for a run that pairs with a full baseline: bga snapshot --fresh-cache -- bst build <target>`
  - None, full candidate: `no earlier full run is stored; for one that pairs with this: bga snapshot --fresh-cache -- bst build <target>`
  - Outside a store: the "none" sentences.
- **Route (bare stamp):** it resolves. In `run_store`, a token shaped like a full stamp, that is no existing path and names a stored run, is read as `@token`. Apply it in `resolve`, `resolve_plane2` and `resolve_member`, so every command gains it. An existing path wins; an unknown stamp keeps today's error.
- **Files:** `bga/compare.py`, `bga/findings.py`, `bga/run_store.py`. Size ~45. `mismatches[].next` stays a string; no schema change.
- **Guard:** `tests/unit/test_a_refused_pair_names_the_run_that_pairs.py`, on a store of full, incremental, full. The printed command is parsed and run and exits without a refusal; a bare stamp resolves.
- **Mutations:** return the newest run of any mode; include incomplete runs; drop the bare-stamp branch.
- **Correct in the row:** "no output names it" -> "the refusal, the last thing printed, does not name it".

## Out of Scope

Auto-pairing across run modes.

## Acceptance Test

With a store of full, incremental, full, the refusal prints a compare step that runs and pairs; `bga compare <bare stamp> @last` resolves or names `@`. Each mutation reddens its case.

# UX-3224: comparing with the earlier full run takes guessing

**Priority:** Medium | **Status:** 🟢 Done | **Found by:** the agent-skills outsider walk, 2026-12-24, main afdd942fc, examples/06 (/mnt/project-files/agent-skills-walk-2026-12-24/) | **Serves:** R1 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_refused_pair_names_the_run_that_pairs.py`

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

## Outcome

### Gap, measured

At 185e2ed3d the run_mode refusal's `Next:` read `the next snapshot compares full against full; …
XDG_CACHE_HOME=$(mktemp -d) bga snapshot -- bst build <target>`, naming no stored run, and
`resolve_member` returned a bare stamp untouched (`baseline directory does not exist`).

### Close, measured

A `macro_micro` store of full, incremental, full:

```text
$ bga compare @prev @last        # exit 6
    Next: 20260101T000000Z is the newest earlier full run and pairs with this one: bga compare @20260101T000000Z @20260103T000000Z — run it in .../proj.
$ bga compare 20260101T000000Z @last      # exit 0, Run Comparison
$ bga compare @20260101T000000Z @20260102T000000Z   # no earlier incremental run
    Next: the next incremental snapshot pairs with this one; for a run that pairs with a full baseline: bga snapshot --fresh-cache -- bst build all.bst
```

`test_a_refused_pair_names_the_run_that_pairs.py` parses the printed command and runs it: 16 passed.

### Mutations

| mutation | reddened |
|---|---|
| newest run of any mode | 10 failed, 6 passed |
| incomplete runs included | 2 failed, 14 passed |
| bare-stamp branch dropped | 3 failed, 13 passed |
| the element and contract filter dropped | 1 failed, 15 passed |
| the store never consulted | 5 failed, 11 passed |
| `@last` for the candidate's stamp | 1 failed, 15 passed |
| later runs counted | 1 failed, 15 passed |
| a path of that name no longer wins | 1 failed, 15 passed |

### Deviation

The helper also skips a run `compare` would refuse for another reason (under half the elements
shared, or a moved contract), so `analyze`'s pairing step does too. The `bst build` line carries
the recorded targets or wrapper, `<target>` only where none is recorded. `--plan` and `bga timeline`
read a bare stamp as well (`tools/bga_timeline.py`, one line, outside the Decision's files).

### Held by the verifier, fixed

After a SIGINT run the refusal advised a `compare` that said NOT COMPARABLE; "no earlier full run
is stored" was said of a stored run that could not pair; a stored `graph.json` of `[]` or
`{"elements": null}` made `analyze @last` and `compare @prev @last` exit 2 (`AttributeError`); the
capture command dropped the recorded `bst` argv and `--jobserver`.

```text
Next: the candidate build did not complete, so no comparison with it is a measurement; capture one that completes: bga snapshot --fresh-cache -- bst build all.bst — run it in .../project.
Next: 20260101T000000Z, the newest earlier full run, did not complete; for one that pairs with this: bga snapshot --fresh-cache -- bst build all.bst — run it in .../project.
```

`analyze` offers no `compare` when `@last` did not complete. A paired run's `graph.json` and
`trace.json` are now loaded before it is named. A `run-context.json` that is not an object is
`IngestionError` (`bga/ingest/loader.py`), and the store listing skips it.

| mutation | reddened |
|---|---|
| the moved-contract filter dropped | 1 failed, 34 passed |
| `shlex.quote` dropped / recorded flags dropped | 1, 1 failed of 35 |
| incomplete candidate: refusal / helper / `analyze`'s step | 1, 1, 2 failed of 35 |
| "cannot pair" said as none stored | 6 failed, 29 passed |
| a malformed graph raised / the trace not read | 5, 2 failed of 35 |
| the run-context object check / the listing's | 2, 2 failed of 35 |
| candidate's own moved contracts ignored / "a incremental" | 1, 1 failed of 35 |

A sweep of random stub stores then found two more: a `run-context.json` with a member of the wrong
type broke `analyze` through the store listing, and `analyze` advised `compare @prev @last` after a
run whose contracts this `bga` has moved past. 887 stores after the fix, no finding. Mutations, each
1 failed of 37: a wrong-typed member raised in the listing, or in the incomplete reason; moved contracts still offered `compare`.

Re-check: the incomplete refusal dropped a recorded `--fresh-cache` (`fresh_flags` now decides both), and "newest earlier full run and pairs" passed over a newer failed one ("run that pairs").
Mutations: the old flag rule, 1 failed of 46; the old wording, 5 failed.

Codex on PR 516: two full runs of one older bga pair, but the refusal asked for two new captures before it looked in the
store, and `analyze` named none. Both now look first. Mutations: the check first again in `compare.py` or
`findings.py`, 1 failed of 48 each. On PR 510: the trace of a
run with a different element set was read before the sets were compared; now after. Mutation: the old order, 1 failed of 49.

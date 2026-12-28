# UX-2904: `sweep` and `floors` end in the builders value to try

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2900 | **Found by:** the agent-skills design review, 2026-12-23 (thread "Design agent skills for bga"; audit on `567443f65`) | **Serves:** R5 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_every_printed_next_step_runs.py`

## Motivation

`bga sweep` ends at "Knee point (PROCESS): capacity 2" and `bga floors` at its pool size. Neither says how to
act on the number or how to check it.

## Decomposition

surfaces: the `sweep and floors` producer in `bga/next_steps.py`; its call site in `bga/cli.py`
inputs: the fixture runs named in UX-2900, in a store and outside one
journey: from the `sweep and floors` answer to the next question
gap: the answer ends without a command

## Required Fix

Where the run is in a store with recorded targets, both end with `bga snapshot -- bst --builders N build TARGETS`
at the knee (sweep) or the proposed builders (floors), then `bga compare @prev @last`. Outside a store, the
reason names the number and the snapshot step is withheld, as `compute_next_steps` withholds it.

## Decision

Files: bga/next_steps.py (`sweep_steps`, `floors_steps`), bga/cli.py (`cmd_sweep`, `cmd_floors`), tests/unit/test_every_printed_next_step_runs.py
Guard: `tests/unit/test_every_printed_next_step_runs.py`
Mutation: print the snapshot step outside a store -> the out-of-store case reds
Model: sonnet, high

## Out of Scope

Changing the knee or the proposal (round 267).

## Acceptance Test

Cases in the UX-2900 guard for each command, in a store fixture and outside one.

## Outcome (round 265, 2026-12-23) — 🟢 Done

**Premise:** held — both ended on a number with no way to try it.

### The gap, measured

`bga sweep tests/fixtures/macro_micro/run` at `448e7245a` ended on `Knee point (PROCESS): capacity 2`, its capacity
note and the `=====` rule; `bga floors` on the same run ended on its `Pool size:` line.

### After

In a store holding two `macro_micro` snapshots, `bga sweep @last` (floors differs in its first sentence):

```text
Next:
  The sweep's knee is where more builders stop paying. Capture a build at 2 to check it, with an empty cache (XDG_CACHE_HOME=$(mktemp -d)) — run it in <project>.
    bga snapshot -- bst --builders 2 build all.bst
  Then whether it helped, against this run — run it in <project>.
    bga compare @<stamp> @last
```

The build is the recorded `argv=` with its `--builders` replaced, so `-o` options survive; behind a wrapper
script there is no step. `compare` names the analyzed run and is withheld where that run failed or its contracts
moved; an incremental run gets neither step. A sweep of another resource offers nothing.

### Mutations verified red and reverted (10)

| # | mutation | reddened |
|---|---|---|
| A1 | the step is printed outside a store | 2 failed, 30 passed (`@prev` has no project, exit 2) |
| A2 | `compare` offered for a refused pair | 1 failed, 31 passed (exit 6) |
| A3 | `--builders` put into a wrapper's command | 1 failed, 31 passed |
| A4 | the recorded command ignored | 1 failed, 31 passed |
| A5 | the recorded `--builders` kept beside the new one | 1 failed, 31 passed |
| A6 | the `Recommendation:` line ignored | 1 failed, 56 passed |
| A7 | `MEMORY BINDS BEFORE THE KNEE` ignored | 1 failed, 56 passed |
| A8 | the run's own builders captured again | 2 failed, 55 passed |
| A9 | a step with no recorded target | 1 failed, 56 passed |
| A10 | `cmd_sweep` passes neither memory reading | 2 failed, 55 passed |

A1's first form (drop `in_store`) reddened by `abspath(None)` crashing, not by a printed step; replaced.
`bga snapshot` steps are parsed, not run: no `bst` here.

### Codex review (PR 489): `command=` split on spaces

`['bst', '--log-file', '/tmp/build logs.txt', 'build', 'all.bst']` came back as two arguments. The capture now writes
`argv=` (JSON) beside `command=`; a capture without it is offered only where `command=` reads `bst build <targets>`,
`--builders` aside. Of 75:

| # | mutation | reddened |
|---|---|---|
| C1 | `argv=` not written | 1 |
| C2 | `argv=` not read | 2 |
| C3 | a truncated `argv=` falls back to the plain build | 1 |
| C4 | an old `command=` split and trusted | 1 |
| C5 | a context with no command taken as none | 1 |
| C6 | an old `--builders` command refused | 1 |
| C7 | no capture context offers nothing | 4 |
| C8 | a decoded `argv=` that is not a list of strings, trusted (Codex pass 3: `argv=42` raised TypeError) | 2 |
| C9 | floors forwarding the count alone: `--jobserver auto` dropped (Codex pass 4), a changed max-jobs dropped, the same count under auto withheld | 1 / 1 / 1 |

### Codex pass 2 (PR 489)

Compare names the analyzed run (`@<stamp> @last`) and is judged against it; an incremental run gets no capture (its
cache is gone), a full one is told to start from an empty cache (UX-2900's T7, T8).

### Deviation from the Required Fix

The step is the knee or nothing: none where the `Recommendation:` line names another count (verifier H1), where the
envelope says the knee does not fit, or where the run already used that count (M1). Outside a store nothing is printed, so no reason names the number there; the knee and `Builders:` lines already do.
The step carries `--builders` alone, not the `--max-jobs` or `--jobserver auto` the `Builders:` line may propose.

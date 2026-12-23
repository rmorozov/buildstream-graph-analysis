# UX-2901: `blast` ends by asking what the fix is worth

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2900 | **Found by:** the agent-skills design review, 2026-12-23 (thread "Design agent skills for bga"; audit on `567443f65`) | **Serves:** R2, R3 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_every_printed_next_step_runs.py`

## Motivation

`bga blast core.bst tests/fixtures/with_timeline/run` ends at "Work is the sum of those elements' own durations". The
reader knows what a change rebuilds but not what making the element faster would buy.

## Decomposition

surfaces: the `blast` producer in `bga/next_steps.py`; its call site in `bga/cli.py`
inputs: the fixture runs named in UX-2900, in a store and outside one
journey: from the `blast` answer to the next question
gap: the answer ends without a command

## Required Fix

On an element target with a run, `blast` ends with `bga whatif RUN --element TARGET` (what it is worth). Where the
project is a git checkout, a second step `bga churn` on that element says how often it changes. A path or
repository target names the elements it resolved to and offers the step for the first.

## Decision

Files: bga/next_steps.py (`blast_steps`), bga/cli.py (`_emit_blast`), tests/unit/test_every_printed_next_step_runs.py
Guard: `tests/unit/test_every_printed_next_step_runs.py`
Mutation: drop the whatif step from `blast_steps` -> the blast case reds
Model: sonnet, high

## Out of Scope

`--no-cost` with no snapshot (no run to price).

## Acceptance Test

A case per target kind in the UX-2900 guard; removing the step reddens its case.

## Outcome (round 265, 2026-12-23) — 🟢 Done

**Premise:** held — `bga blast` ended on its note about work.

### The gap, measured

`bga blast core.bst tests/fixtures/with_timeline/run` at `448e7245a`, last lines:

```text
  Cost: 43.2 s of build work, measured for 9 of 9

  Work is the sum of those elements' own durations, not wall clock.
```

### After

```text
  Work is the sum of those elements' own durations, not wall clock.

Next:
  What making core.bst instant would save this build.
    bga whatif tests/fixtures/with_timeline/run --element core.bst
```

In a git checkout holding the element's `.bst` file a second step, `bga churn --target core.bst`, follows. A path, url
or junction target names the first element it resolved to. No step for `--no-cost` with no run, and none from
`whatif` on an element with no measured duration (`toolchain.bst`), which `whatif` refuses.

### Mutations verified red and reverted (6)

| # | mutation | reddened |
|---|---|---|
| A1 | `blast_steps` drops the whatif step | 3 failed, 7 passed |
| A2 | the step is offered for an unmeasured element | 1 failed, 9 passed (`Refused: ... toolchain.bst`) |
| A3 | the churn step is offered outside a checkout | 3 failed, 7 passed (`no project.conf in .`, exit 2) |
| A4 | `--project` left off the churn command | 1 failed, 46 passed (final tree) |
| A5 | the git-history check dropped | 1 failed, 46 passed (final tree) |
| A6 | the guard's fixture keeps an inherited `GIT_DIR` | 2 failed, 65 passed; the throwaway repository it named gains a commit |

A6 was found the hard way: under `rebase --exec` the fixture's `git init` and `commit` acted on the real repository
and set `core.bare = true` in the shared config, which was restored by hand. The guard now drops `GIT_DIR` and kin.

### Codex pass 2 (PR 489)

`whatif` is gated on the analyzed durations `blast()` hands back (none under `--no-cost`); churn gets the build's
`-o` options and is offered only where churn's own loader accepts them (UX-2900's T1-T4).

### Deviation from the Required Fix

The whatif step is withheld where the element has no measured duration. The churn step also needs the element's own
file under `element-path`, so a junction-qualified element gets none. No url case: the fixtures hold no url source.

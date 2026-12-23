# UX-2905: `compare` ends in a step chosen by its verdict

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2900 | **Found by:** the agent-skills design review, 2026-12-23 (thread "Design agent skills for bga"; audit on `567443f65`) | **Serves:** R1, R4 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_every_printed_next_step_runs.py`

## Motivation

`bga compare` ends at its verdict. What to do next differs by verdict and lives in docs prose.

## Decomposition

surfaces: the `compare` producer in `bga/next_steps.py`; its call site in `bga/cli.py`
inputs: the fixture runs named in UX-2900, in a store and outside one
journey: from the `compare` answer to the next question
gap: the answer ends without a command

## Required Fix

Regressed: `bga correlate CANDIDATE` where Plane 2 is beside it, else `bga blast` on the largest grower.
Different work: a pair that `compare` accepts, as `compute_next_steps`' `compare-with-a-run-that-pairs` names it.
No change beyond noise: `bga baseline` to widen the band. Improved: none.

## Decision

Files: bga/next_steps.py (`compare_steps`), bga/cli.py (`_execute_compare_and_write`), tests/unit/test_every_printed_next_step_runs.py
Guard: `tests/unit/test_every_printed_next_step_runs.py`
Mutation: map the regressed verdict to the baseline step -> the regressed case reds
Model: sonnet, high

## Out of Scope

The CI comment format and exit codes.

## Acceptance Test

One case per verdict in the UX-2900 guard; each step parses and runs on the fixture pair.

## Outcome (round 265, 2026-12-23) — 🟢 Done

**Premise:** held — `compare` ended on its verdict's tables.

### The gap, measured

`bga compare` of two `macro_micro` runs at `448e7245a` ended on the `Untracked Tail` attribution row and the `=====`
rule, with no command.

### After

The fixture against a copy with `app.bst` 20 s longer (`Verdict: REGRESSED`, +43.4%), with `--candidate-plane2`:

```text
Next:
  app.bst grew the most beyond the median ratio x1.000: what changing it rebuilds.
    bga blast app.bst <candidate>
  Plane 2 of the candidate; it ranks elements by their impact on this run, not by what changed.
    bga correlate <candidate> <report>
```

`blast` leads: the element furthest above what the element table ranks by (the residual beyond the median ratio, the
raw delta under 3 timed elements). `correlate` follows only where the passed or sibling report loads with
`by_element`, the passed one spelled absolute. `different_work` in a store names `bga compare @<older> @<candidate>`:
the newest run that built the same elements, in the same run mode, not failed, under the same compared contracts.
Every other verdict prints nothing, as do json and ci-comment.

Verifier holds on the first cut, each with a case now: the largest raw delta named `core.bst` where everything ran
x1.3 and `lib-a.bst` 4 s more (H2); `correlate` led with "compute-bound or badly built" (M2); a relative report path
failed from the directory the step names (H3); an empty sibling report was offered and exited 2 (Low).

### Mutations verified red and reverted (18)

| # | mutation | reddened, of 67 |
|---|---|---|
| A1 | the regressed verdict mapped to `bga baseline` | 9 |
| A2 | the smallest grower, not the largest | 4 |
| A3 | ranked by raw delta under a median ratio | 1 |
| A4 | an element that did not grow counted | 1 |
| A5 | `correlate` before `blast` | 4 |
| A6 | the passed report left relative | 1 |
| A7 | the sibling report spelled out | 1 |
| A8 | the report not loaded | 2 |
| A9 | a list holding `by_element` taken for a report | 1 |
| A10 | a sibling report ignored | 1 |
| A11 | the `different_work` gate dropped | 2 |
| A12 | the baseline not excluded from the pair | 1 |
| A13 | the same-elements clause dropped | 1 |
| A14 | the run-mode clause dropped | 1 (exit 6) |
| A15 | the failed-build clause dropped | 1 |
| A16 | the contracts clause dropped | 1 (exit 6) |
| A17 | improved and no-change take the regressed branch | 4 |
| A18 | a regression gets no step | 8 |

`improved` and `no change` first passed whatever branch they took: nothing grew, and outside a store the pair branch
was already excluded. They now pass Plane 2, and have twins in a three-run store.

### Deviation from the Required Fix

No `bga baseline` step for no change beyond noise: it needs a remote that publishes captures, which a printed line
cannot know. `correlate` is offered second, not first, on a regression. `_pairable_baseline` judges run modes only, so
the different-work pair is selected here instead. `host_speed` and `not_comparable` print nothing. `bga snapshot`'s
own compare now ends in this block.

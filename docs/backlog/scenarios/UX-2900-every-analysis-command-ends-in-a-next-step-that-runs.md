# UX-2900: every analysis command ends in a next step that runs

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the agent-skills design review, 2026-12-23 (thread "Design agent skills for bga"; audit on `567443f65`) | **Serves:** R1, R2, R4, R5 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_every_printed_next_step_runs.py`

## Motivation

Only `bga analyze` prints a `Next:` block (`compute_next_steps`, `bga/findings.py`; `UX-218`). On `567443f65`,
`correlate`, `whatif` with a selection, `blast`, `sweep`, `floors`, `graph` and `compare` end with no command:
the reader of each must know which of 33 commands answers the follow-up question. The agent-skills design
(2026-12-19) proposed runbooks for that route; its review found the tool's own `Next:` block the cheaper home,
because it ships in the wheel and cannot drift from the parser.

## Decomposition

surfaces: a new `bga/next_steps.py` (step shape, text renderer); `bga/cli.py` wiring; the guard
inputs: each command's text output on `tests/fixtures/with_timeline/run` and `tests/fixtures/macro_micro/`
journey: from any answer to the next question
gap: one command advises; the rest leave the reader at a dead end

## Required Fix

One step shape for every producer, the one `compute_next_steps` publishes: `id`, `reason`, `argv`,
`follows_from`. One renderer prints a `Next:` block last in text output, two lines per step as `analyze` does. JSON
output is unchanged this round: a `next_steps` key on five more contracts is its own row (UX-2906). `compute_next_steps` itself is not moved or changed (round
267 owns it). A producer that cannot spell a command exactly returns no step.

## Decision

Files: bga/next_steps.py, bga/cli.py, tests/unit/test_every_printed_next_step_runs.py
Guard: `tests/unit/test_every_printed_next_step_runs.py`
Mutation: `render(steps)` returns `[]` for no steps (drop the `return []` guard so an empty list prints a bare `Next:`) -> the guard's no-dangling-heading case reds; a producer step with `--no-such-flag` -> the parse case reds
Model: sonnet, high

## Out of Scope

The analyze steps; the page; per-command choices (UX-2901..2905).

## Acceptance Test

`tests/unit/test_every_printed_next_step_runs.py` collects every step from every producer on the
fixtures, parses it with the real parser, runs it, and requires exit 0 and no `Refused` line in its output.
Mutation: a producer emitting a flag the parser lacks, or a step that refuses, reddens it.

## Outcome (round 265, 2026-12-23) — 🟢 Done

**Premise:** held — only `analyze` printed a `Next:` block.

### The gap, measured

`grep -c '^Next:'` on each command's text output at `448e7245a`, on `macro_micro` (`blast core.bst` and `whatif
--element core.bst` on `with_timeline`):

```text
blast 0   whatif 0   correlate 0   sweep 0   floors 0   compare 0   graph 0   analyze 1
```

### After

`bga/next_steps.py` holds the step shape, `render` (two lines a step, `[]` for none) and `appended`; the per-command
producers are UX-2901..2905. The guard reads each step from the printed text, parses it with the real parser and runs
it.

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| A1 | `render` drops `if not steps: return []` | 1 failed, 4 passed (`test_no_steps_print_no_heading`) |
| A2 | `analyze`'s printer appends `--no-such-flag` | 3 failed, 2 passed (`the parser rejects ...`) |

### Codex pass 2 (PR 489): every producer against every input class

Fixed cells are named for what went wrong; each has a guard case and a mutation below. `-` is no such step.

| producer | span dropped | options, spaces | wrapper | older run | Plane 2 report | refused selection |
|---|---|---|---|---|---|---|
| blast | priced it: fixed | churn ignored `-o`: fixed | - | another store's project unnamed: fixed | - | churn refuses, `--no-cost` priced: fixed |
| whatif | ok | re-capture dropped them: fixed | split on spaces: fixed | ok | ok | ok |
| correlate | gate on raw trace: fixed | - | - | ok | refuses itself | ok |
| sweep, floors | ok | ok | ok (withheld) | `@prev` another run: fixed | - | incremental, failed, contracts, flags: fixed |
| compare | ok (C1-C10) | - | - | ok | empty, list, unreliable offered: fixed | ok |

| # | mutation (of 97) | reddened |
|---|---|---|
| T1 | `blast` gated on raw trace spans | 2 |
| T2 | `correlate` ungated; given no durations; `blast()` hands none on | 1; 3; 6 |
| T3 | churn without `--option`; without churn's own refusal | 1; 7 |
| T4 | churn's project unnamed for another store; for `--project` | 1; 1 |
| T5 | re-capture rebuilt from targets; a wrapper given `--builders` | 7; 1 |
| T6 | `jobserver`, `plan`, `bst_patch` not read | 1; 1; 1 |
| T7 | compare against `@prev` | 4 |
| T8 | incremental, failed, contracts not judged; no cache sentence | 1; 1; 1; 1 |
| T9 | an empty, list or unreliable report offered | 1; 1; 1 |

Not reconstructible, so not repeated: `--recc-metrics`, `--inhibit`, `--no-inject`, `--lto-cap`, `--wrapper-dir`
(unrecorded). `analyze`'s own measure-again (`findings.py`) still splits `command=` and drops `bst` options.

### Deviation from the Required Fix

`graph`, named in the Motivation, has no producer: none of UX-2901..2905 asks for one. `render` quotes with
`shlex.join`, so a run path with a space pastes. UX-2906 (JSON) stays open; JSON output is unchanged.

# UX-2900: every analysis command ends in a next step that runs

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the agent-skills design review, 2026-12-23 (thread "Design agent skills for bga"; audit on `567443f65`) | **Serves:** R1, R2, R4, R5 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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

# UX-3730: `bga --help` lists commands by what they need, never by what a reader wants to know

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the role audit of 2026-12-26, chosen by the owner | **Serves:** R6, R7 and R8 first, whose answers no help names | **Topic:** docs | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_the_help_answers_each_role.py

## Motivation

A small model with only the installed `bga` was asked 16 questions in the words of the eight roles, three times each, on a made-up project of 14 elements:

```text
R1-R5    29 of 30 right
R6-R8     6 of 18 right: the queue wait, the worst case, the price of a fix
```

It answered "how long did I wait in the queue" with the scheduler's 3.75 s; the capture held 665 s.

## Decomposition

surfaces: `bga/needs.py`, `bga/cli.py`; `docs/design/roles.md`, `docs/guides/cli.md`, `AGENTS.md`
gap: the top help groups 39 commands by need, and a reader who does not know the command's name reads page after page
track: bounded

## Required Fix

`needs.ASKS`: each role's question and the commands that answer it, one line a role, printed first under `bga --help`. `roles.md` and `cli.md` hold the same questions.
The line opens with the question, not with a job title: a title says who sits there, not what they came for.

## Out of Scope

A `bga guide` command; the page's own reader questions, which are about one build.

## Acceptance Test

The questions equal those of `roles.md`; each command exists and each switch is in its help. Dropping the block, changing a question or misspelling a switch reddens it.

## Outcome (round 322, 2026-12-26)

**Premise:** held. The block costs 9 lines of `bga --help`, whose cap in `test_help_is_short.py` moves to 73.

Four wordings of the left column were tried on ten new questions, three times each, by a small model with the installed `bga` alone; the key came first.

| left column | right, of 30 | text read |
|---|---|---|
| no block | 19.5 | 1007k characters |
| job titles | 29 | 588k |
| "I own ..." | 29 | 592k |
| the question asked, chosen | 29.5 | 586k |

A title serves an agent as well as a question does. The owner chose the questions. On the built version all 32 questions, three times each, came out right
(96 of 96; the ten new ones read 488k), commands with a setting judged as written.

Questions, keys, answers and the script: `docs/audits/data/round-322-role-questions/`, added on Codex's finding.

The verifier then removed `moves` from R3's line, which ranks moves by rebuilds saved, and named `--min-efficiency` as a gate: it exits 5 on two equal builds.

| # | mutation | reddened |
|---|---|---|
| M1 | the block dropped from the help | `test_the_help_answers_each_role.py` |
| M2 | a question changed on one side | `test_the_help_answers_each_role.py` |
| M3 | a switch or a command misspelled, 4 | `test_the_help_answers_each_role.py` |

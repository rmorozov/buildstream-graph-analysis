# UX-3700: `bga --help` does not say that stored captures answer how long builds wait for a machine

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the question test of 2026-12-25 (round 318) | **Serves:** a build team, or its agent, that sizes machines from captures it has | **Topic:** docs | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_every_command_says_what_it_needs.py

## Motivation

Fourteen questions were each put to a small model three times, with an installed `bga` and no documents. Two were wrong each time, and both
answers exist:

```text
question                                                              right   what the model answered
300 builds a day on 4 machines: how long do builds wait?              0 of 3  "no bga command models queueing" (it is `snapshot --capacity 4,300`)
which elements rebuild most often, on a machine that never had bga?   0 of 3  `churn` (it is `cache-logs`)
```

`bga --help` lists `snapshot` under "take a capture (runs your build)", as "the whole local loop"; `cache-logs` reads "Plane 3: mine BuildStream's
own element logs".

## Decomposition

surfaces: `bga/needs.py`, `bga/tools_dispatch.py`, the table in `docs/guides/cli.md`
gap: a switch of a command that builds needs no build, and the list is by command
track: bounded

## Required Fix

`bga --help` and `cli.md`'s table list `snapshot --capacity` beside the commands that read several captures. `cache-logs` is described by what it answers.

## Out of Scope

A command of its own for the switch; `--aggregate`, which is one line more in a list at its bound; an example per command.

## Acceptance Test

The listed switch stands under the group of what it needs, and answers from a store with no `bst` on `PATH`. Taking the switch off the list reddens it.

## Outcome (round 318, 2026-12-25)

**Premise:** held. The question test asked each question three times, with the installed package only.

**After**, the same questions and model on this tree: the machine question 0 of 3 to 3 of 3, past builds' logs 0 of 3 to 2 of 3. The whole set of
fourteen went from 32.5 to 37.5 of 42, with 190 commands where it took 234. A second set of twelve, written and scored by an agent that had not
seen the change, read 34 before and 33 after of 36: no change within three tries a question.

`bga --help` lists `snapshot --capacity N,RATE` under the commands that read several captures; `cache-logs` reads "What past builds rebuilt, how often
and at what cost, from BuildStream's logs".

**Mutations** (`test_every_command_says_what_it_needs.py`): the switch off the list, 2 failed; under the wrong group, 1 failed.

**Deviation:** `TOP_LEVEL_CAP` in `test_help_is_short.py` goes from 62 to 63 lines for the listed switch. A verifier found that the first text asked for
two captures where the model needs three of one host class; the test now runs both.

**Codex on PR 550** found these scores with nothing to check them by. The questions, keys, 156 answers and scores are now in
[`round-318-question-test`](../../audits/data/round-318-question-test/README.md).

# UX-3700: `bga --help` does not say that stored captures answer how long builds wait for a machine

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the question test of 2026-12-25 (round 318) | **Serves:** a build team, or its agent, that sizes machines from captures it has | **Topic:** docs | **Area:** bga | **Shape:** judgement | **Reading:** container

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

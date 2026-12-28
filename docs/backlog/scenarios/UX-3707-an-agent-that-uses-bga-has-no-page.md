# UX-3707: an agent that uses `bga` on a project has no page; `AGENTS.md` speaks to one that changes it

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the analysis of 2026-12-25, chosen by the owner for the next release | **Serves:** a coding agent on a BuildStream project | **Topic:** docs | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_every_printed_next_step_runs.py

## Motivation

`AGENTS.md` is 31 lines, all of them for a contributor and a reviewer. An agent that opens the repository to learn how to use `bga` is sent to
`CLAUDE.md`, which is about rounds, tracks and guards. A project that builds with BuildStream has nothing to put in its own `AGENTS.md`.

## Decomposition

surfaces: `AGENTS.md`; pointers in `README.md` and `docs/README.md`
gap: one page for two readers, written for one
track: bounded

## Required Fix

Two parts: "Using bga", with a block to paste into a project's own `AGENTS.md`, and "Changing bga", today's text unchanged. The block names the
commands that lead to the others.

## Out of Scope

Agent skills and a `bga guide` command (the owner declined both).

## Acceptance Test

Every command in the block runs on a store of two captures. A command that `bga` rejects, written into the block, reddens it.

## Outcome (round 319, 2026-12-25)

**Premise:** held. "Changing bga" is the old text, word for word.

The verifier followed the block on a store and was refused: a full build and the rebuild after an edit do not compare. The block now captures both builds with
`--fresh-cache` and says what the other pair gets.

| # | mutation | reddened |
|---|---|---|
| M1 | a flag `bga` rejects in a command, `bga doctor` included, 2 | `test_each_command_in_it_runs`, 1; and `test_it_starts_with_doctor` |
| M2 | `json-brief` left out | `test_what_it_says_the_short_document_holds` |
| M3 | the sentence on the refused pair reversed | `test_it_says_what_a_full_build_beside_a_rebuild_gets` |

No measurement shows that an agent does better with the block; the question test of round 318 found most of `bga` without it.

# UX-3312: each command's help opens with what it needs

**Priority:** Medium | **Status:** 🟢 Done | **Found by:** a field report to the owner, 2026-12-24, reproduced on main `68951f237` | **Serves:** R1, R2, R4, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_every_command_says_what_it_needs.py`

## Motivation

Of 18 commands' `--help` read, `churn` alone said that no build is needed. `bga snapshot --help` listed 30 switches in
one list, so a reader could not tell which record more, which change the build, and which only read or prune stored
captures. The run argument's own example was `~/.buildstream/cache/artifacts/run-<uuid>`, a path nothing writes.

## Decomposition

surfaces: every command's `--help`; `tools/bga_snapshot.py`'s parser; the run argument's help in `bga/cli.py`
inputs: every command, and `capture` and `jobserver` subcommands
journey: a reader checks one command before running it
gap: the need was in the guides, or nowhere

## Required Fix

The first line of each command's help is `Needs: ...`, from the table `UX-3311` adds. `snapshot --help` has
three switch groups: recorded beside the build, changes the build, no build. The run argument's example is `@last`.

## Out of Scope

The switches' behaviour and defaults (`UX-3225` owns the defaults' wording).

## Acceptance Test

The guard reads each command's help and compares its first line with the table, and requires every `snapshot` switch to
sit in the group it belongs to. Mutation: a switch moved to another group, or a `Needs:` line not printed, reddens it.

## Outcome

**Premise:** held.

The first line of all 36 commands' help, `junction-cost`'s and five subcommands' is `Needs: ...`. `bga snapshot --help`
is 74 lines, from 67: three headings and their blank lines. `python3 -m tools.NAME --help` prints no such line, since
the program does not know its command's name.

| # | mutation | failed |
|---|---|---|
| N2 | an alias's line is not printed | 23 |
| N3 | the parser's line is not printed | 19 |
| N4 | `--prune` joins the group that changes the build | 1 |
| N7 | any trailing `--help` is this command's | 4 |

# UX-3311: `bga --help` groups the commands by what they need

**Priority:** Medium | **Status:** 🟢 Done | **Found by:** a field report to the owner, 2026-12-24, reproduced on main `68951f237` | **Serves:** R1, R2, R4, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_every_command_says_what_it_needs.py`

## Motivation

`bga --help` listed 17 commands under "positional arguments" and 19 under "capture, analysis and conversion", a split
by code layout. Nothing said that 13 of them read one finished capture, or that `churn` and `cache-logs` need no
capture at all.

## Decomposition

surfaces: `bga --help`; a new `bga/needs.py`
inputs: the 36 commands the parser and the alias table hold
journey: a reader with a capture and no `bst` looks for what still works
gap: the list had no column for what a command needs

## Required Fix

One table in code, command to group and need. `bga --help` prints the groups from it: read one capture, compare
captures, before any capture, take a capture, the pieces `snapshot` runs, maintainer tools.

## Out of Scope

Renaming or removing commands.

## Acceptance Test

The guard requires the table to hold exactly the commands `bga` has, each once, and the help to print each under its
own group. Mutation: a command dropped from the table reddens it.

## Outcome

**Premise:** held.

`bga --help` was 59 lines in two lists; it is 60 in six groups, every command once. `bga/needs.py` holds the table;
`tools_dispatch.format_tool_help` prints it, with the parser's own help text for its commands. The cap rose by one.

| # | mutation | failed |
|---|---|---|
| N1 | `cutoff` leaves the table | 2 |

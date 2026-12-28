# UX-3733: help and reports print task numbers a user cannot look up, and few Directions name a command

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the role audit of 2026-12-26, chosen by the owner | **Serves:** everyone who reads the terminal | **Topic:** docs | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_no_printed_string_names_a_task.py

## Motivation

`grep` over the 39 help pages found 32 task numbers on 10 of them, and a report prints `UX-1004`. An installed `bga` holds no backlog. Of the 21
Directions, 6 name a command. `roles.md` calls R6 unserved, though `UX-594` is done.

## Decomposition

surfaces: the printed strings of `bga/` and of the tools it dispatches to; `directions.md`, `roles.md`
gap: `UX-1142`'s guard reads the page alone
track: bounded

## Required Fix

No printed string names a task, and no help a Part of the specification. Each Direction has a `Commands:` line. `roles.md` says what R5-R8 have now.

## Out of Scope

Comments, docstrings and the documents, where a number is a link; `row` in the pool preflight's JSON, a published field.

## Acceptance Test

Every string of the modules is read, docstrings aside. A number put back in a help or a report line reddens it, and so does a Direction that names an unknown command or none.

## Outcome (round 322, 2026-12-26)

**Premise:** held. The syntax trees of the 13 tools changed for their text alone equal the ones on `main`, strings aside, the tracer among them.
`tools/bga_snapshot.py` and `tools/bga_view.py` change for UX-3731 and UX-3735 as well.
Five test files quoted an old text and one guide did; they quote the new one. A published field may still hold `Part 13`.

| # | mutation | reddened |
|---|---|---|
| M1 | a number in a command's help, `bga reuse` included, 2 | `test_no_printed_string_names_a_task.py` |
| M2 | a number in a report line | `test_no_printed_string_names_a_task.py` |
| M3 | a Direction names no command | `test_no_printed_string_names_a_task.py` |
| M4 | a Direction names an unknown one | `test_no_printed_string_names_a_task.py` |

# UX-3313: the documents say what you can do with what you have

**Priority:** Medium | **Status:** 🟢 Done | **Found by:** a field report to the owner, 2026-12-24, reproduced on main `68951f237` | **Serves:** R1, R2, R4, R5 | **Topic:** docs | **Area:** unassigned | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_every_command_says_what_it_needs.py`

## Motivation

`README.md` had a section on a synthetic store, `real-project.md` a seven-row table asking "needs a live `bst`?", and no
document said what a reader with only a bundle, only a project, or neither can run.

## Decomposition

surfaces: `README.md`, `docs/README.md`, `docs/guides/{cli,real-project,sharing-a-capture}.md`
inputs: the six things a reader can have
journey: a stranger lands on the README with a bundle from a colleague
gap: each document answered for a reader who can build

## Required Fix

The README has one table from what you have to what you can run; `real-project.md` links it in place of its own; `cli.md`
holds the full table, one row a command, printed from `bga/needs.py`; `sharing-a-capture.md` opens a bundle directly.
The README's history of its own report moves out.

## Out of Scope

The order of `real-project.md`'s steps; a page of its own for the graph owner.

## Acceptance Test

The guard compares `cli.md`'s table with the one in code, and each command in the README's table with the group it is
listed for. Mutation: a row edited in either reddens it.

## Outcome

**Premise:** held.

The README's table stands where the synthetic store's section was, its walk under it; `cli.md` holds the table of
`bga/needs.py` whole; `real-project.md`'s seven rows are a paragraph and two links; `sharing-a-capture.md` has a sixth
step that opens a bundle. The README is 354 lines, from 343.

| # | mutation | failed |
|---|---|---|
| N5 | a need edited in `cli.md` | 1 |
| N6 | `sweep` listed for a project with no capture | 1 |

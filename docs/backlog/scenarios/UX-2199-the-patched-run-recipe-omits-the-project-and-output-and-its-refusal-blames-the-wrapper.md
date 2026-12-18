# UX-2199: the patched-run recipe omits the project and output, and its refusal blames the wrapper

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** walk seed 11, findings 1, 2 and 10 (2026-12-16) | **Serves:** R2, R3 | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write (`test_the_patched_run_recipe_runs_as_printed.py`)

## Motivation

`jobserver.md`'s "Trying it on your own project" prints `bga capture run --jobserver off -- /venv/bin/bst --builders N
build TARGET` with no `PROJECT_DIR OUTPUT`. Typed as printed (walk seed 11, `bb15f7c8`): step 1 takes the `bst` path as
the project ("`.../venv/bin/bst/.bga/tmp` is not writable (Not a directory)"); step 2 exits 2 with "`--bst-patch`: needs
`bst` itself after --, not a wrapper command", which names the wrong cause. The section's "the protocol page's
patched-scheduler row" names no file (`docs/design/jobserver-protocol.md`).

## Decomposition

Input classes: both positionals missing; one missing; options after the positionals. Journey: the guide's two steps.

## Required Fix

The two steps carry `PROJECT_DIR OUTPUT`; the refusal says the positionals are missing when they are; the protocol row
is a link.

## Out of Scope

The launcher's own refusals, which `UX-2212` guards.

## Acceptance Test

Both steps parse as printed, and `--bst-patch` with no positionals names them (container).

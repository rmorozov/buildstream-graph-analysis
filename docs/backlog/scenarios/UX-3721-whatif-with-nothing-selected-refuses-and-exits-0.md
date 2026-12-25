# UX-3721: `bga whatif` with nothing selected refuses and exits 0

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** walk seed 12, finding 1 (2026-12-25) | **Serves:** R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`bga whatif tests/fixtures/macro_micro/run` prints "Refused: No elements selected: that is not a question about this build" and exits `0`
(`0e8e0747d`). Since `UX-2193` a name it cannot find exits `2`, so a script tells one refusal from an answer and not the other.

## Decomposition

Input classes: no selection; a selection; text and JSON. Journey: a script around `bga whatif`.

## Required Fix

A `whatif` with no element, edge or split exits `2`, or its help says that it exits `0` and why.

## Out of Scope

Any other command's answers and exit codes.

## Acceptance Test

`bga whatif RUN` exits `2` in text and in `--format json`; with `--element core.bst` it exits `0` (container).

# UX-3721: `bga whatif` with nothing selected refuses and exits 0

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** walk seed 12, finding 1 (2026-12-25) | **Serves:** R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3776; the guard is that row's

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

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3776`](UX-3776-a-command-does-not-say-what-the-run-beside-it-holds-or-answers-a-mistake-with-silence.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

# UX-3723: `bga extract` blames the log of a build that `bst` refused to start

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** walk seed 12, finding 4 (2026-12-25) | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3771; the guard is that row's

## Motivation

With `buildstream-plugins` missing, `bga wrap . a.log -- bst build all.bst` exits `255` with the error of `bst` in the log. `bga extract` then says "this
log does not look like it came from a real `bst build`" and exits `1` (`0e8e0747d`, BuildStream 2.8.1). It did; `bst` ended before its header.

## Decomposition

Input classes: a log whose `bst` failed at load; a truncated log; a file that is no log. Journey: `bga wrap`, then `bga extract`.

## Required Fix

Where the log holds an error of `bst` and no `Targets:` line, the refusal quotes that error.

## Out of Scope

Any other command's answers and exit codes.

## Acceptance Test

A log cut from such a run is refused with the line `bst` printed; a file that is no log keeps the sentence it has (container).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3771`](UX-3771-a-capture-says-nothing-or-the-wrong-thing-about-what-it-did.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

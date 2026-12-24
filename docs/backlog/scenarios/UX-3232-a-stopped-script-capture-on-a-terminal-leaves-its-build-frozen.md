# UX-3232: a stopped script capture on a terminal leaves its build frozen

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker on PR 511, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Medium:** `tools/bst_run_wrapped.py` · signal

**Guard:** none — open; the Acceptance Test names it

## Motivation

On a terminal, a script runs `/path/bst build all.bst` in its own group. The stop's SIGINT makes `bst` stop its jobs and ask "(c)ontinue
(q)uit (t)erminate". A SIGTERM to bga, or a Ctrl-C nobody answers, then ends `bst` at the grace, and its buildbox-run, bwrap and sh stay in
state T: 9 processes, on main `3958633f6` (real BuildStream, `TTY=1 r.py main path`, the steward's `joint-507-511-breaker`).
bga names them as left behind and does not end them. A direct `bst` has `_Stop.unanswerable`, which a script's does not reach.

## Decomposition

surfaces: `_Stop.unanswerable`, `_Stop.tree` in `tools/bst_run_wrapped.py`
input classes: SIGINT answered, unanswered and pressed twice; SIGTERM, SIGHUP; `bst` by its path and through the shim
gap: whether a script's `bst` asks is not known, and its stopped jobs are in sessions of their own

## Required Fix

A capture that has ended leaves no process of its build stopped: the question is not asked where nobody can answer, or its jobs are ended.

## Out of Scope

An answered question: `t` ends the build cleanly in 2.3 s.

## Acceptance Test

The script above on a terminal, SIGTERM to bga, and a Ctrl-C without an answer: nothing of the build is left 1 s after the exit (container).

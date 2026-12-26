# UX-3771: a capture says nothing, or the wrong thing, about what it did

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `tracer` · message, `capture` · message

**Guard:** none — open, no guard named yet

## Motivation

A finished build is told as unfinished, a shim killed before its mark as no build, a refused samples file goes unsaid, and element names fall back to the short form without a word. A reader then doubts a good capture or trusts a poor one.

The lines that wait with it: `dev_lows.py --group tracer message`, `dev_lows.py --group capture message`.

## Joined

Closed into this row in round 325; each file keeps its case and its reading.

- [`UX-2192`](UX-2192-a-capture-with-no-build-roots-says-it-credits-by-short-name.md) a capture with no build roots says it credits by short name. *Filed after 2026-12-13, not run again.*
- [`UX-3723`](UX-3723-extract-blames-the-log-of-a-build-that-bst-refused.md) `bga extract` blames the log of a build that `bst` refused to start. *Filed after 2026-12-13, not run again.*

## Decomposition

surfaces: `tools/bst_native_build_tracer.py`, `tools/bst_run_wrapped.py`, `tools/bst_log_to_chrome_trace.py`, `tools/bst_extract_run.py`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Required Fix

Each capture's last lines say whether a build ran and ended, and name each file or fact that it could not get.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

Each case of the group prints its own sentence. Mutation: one sentence left out.

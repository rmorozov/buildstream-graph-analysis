# UX-2937: the Perfetto refusal blames a plane the timeline does not need

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** review 59, 2026-12-23 | **Serves:** R1, R2 | **Topic:** viewer | **Area:** bga-viewer | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_page_says_it_in_the_readers_words.py`

## Motivation

`bga view --perfetto` on a run without a timeline exits 7 and says "`bga snapshot` keeps the raw Plane 2 log by default; a
capture taken with --no-keep-raw, or before UX-188, has only the processed report". `has_timeline` in `tools/bga_view.py`
asks for `build.log` alone: a run without the raw Plane 2 log hands over its Plane 1 timeline, and re-capturing with it does
not cure a missing build log.

## Decomposition

surfaces: the refusal in `tools/bga_view.py`
input classes: no `build.log`; `build.log` without the raw Plane 2 log
gap: the text names the second class for the first
track: judgement

## Required Fix

The refusal names the build log, and the capture that writes it.

## Out of Scope

What the timeline holds without Plane 2, which `UX-2936` says on the page.

## Acceptance Test

On a snapshot whose `build.log` is removed the refusal names the build log and not Plane 2; the old text reddens it.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3776`](UX-3776-a-command-does-not-say-what-the-run-beside-it-holds-or-answers-a-mistake-with-silence.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

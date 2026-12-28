# UX-3086: the doctor says auto pays for ptrace on the census's elements alone

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** UX-3062 | **Found by:** review 62, 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3776; the guard is that row's

## Motivation

`tools/bga_doctor.py`'s `static-blind-spot` remedy says `--trace-spine=auto` "pays the ptrace cost only for the elements the census says the
hook is blind for". Since `UX-3062` a sandbox that runs bazel is traced too, whatever the census says (`bwrap_shim.py`), so a reader who
sizes the cost by that line misses it. `docs/guides/real-project.md` pastes the line.

## Decomposition

surfaces: the remedy in `tools/bga_doctor.py`; the pasted output in `docs/guides/real-project.md`
input classes: a project with a static element; one with a bazel element beside it
guards: the remedy names both

## Required Fix

The remedy names the sandboxes that run bazel beside the census's elements, and the guide's paste follows it.

## Out of Scope

What `auto` traces (`UX-3062`).

## Acceptance Test

The printed remedy names both cases; with the bazel half removed from the text, the guard is red.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3776`](UX-3776-a-command-does-not-say-what-the-run-beside-it-holds-or-answers-a-mistake-with-silence.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

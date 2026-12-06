# UX-1914: an unread MAKEFLAGS append leaves the earlier width in the classifier's fold

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** Codex r4816695175 on #392 (9ba153e7) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`pool_escapes.jobs_word(["GNUMAKEFLAGS=-j8", "GNUMAKEFLAGS+=-j$(N)"], False)` returns `8`: an append whose value the
classifier cannot read is skipped, so the fold keeps the `-j8` before it, while make 4.3 expands `$(N)` and the build
peaks at 1. `MAKEFLAGS=-j8 MAKEFLAGS+=-j$(N)` reads `8` the same way (measured on 9ba153e7).

## Decomposition

surfaces: `jobs_word` (`pool_escapes.py`)
guards: `=`, `:=`, `+=` before an unread `+=`, on MAKEFLAGS and GNUMAKEFLAGS, a later readable `-j` after it
gap: an unread append is skipped instead of making its fold's width unknown
track: judgement — an unread value poisons its fold until the next plain assignment

## Required Fix

An assignment the classifier cannot read makes its fold's width `UNREAD` until a later `=` or `:=` resets the fold;
an option's `-j` still wins.

## Out of Scope

A command-line width on 4.2.1 (`UX-1913`).

## Acceptance Test

`GNUMAKEFLAGS=-j8 GNUMAKEFLAGS+=-j$(N)` and the MAKEFLAGS spelling read `UNREAD`; `... MAKEFLAGS=-j3` after them reads
`3`; `-j2` on the command line reads `2`. Mutation: the skip restored (red).

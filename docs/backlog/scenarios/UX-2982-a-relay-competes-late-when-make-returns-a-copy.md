# UX-2982: a relay competes late when make returns a copy in between

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 270's breaker, second sighting of its file and class (`UX-2414`), 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3761; the guard is that row's

## Motivation

Beside a byte left up and tokens that never rest 50 ms, a relay competes every 12 to 14 s, not 11, when its make returns a copy in between:
a copy left in make's pool restarts the 10 s clock. Round 258 read the same file and class twice: a copy make returns and retakes between two
steps never resets the wait, and an offer won from a make with jobs still ready drops the elapsed wait from every row.

## Decomposition

surfaces: `relay_yields` and `relay_step` in `tools/jobserver/client/token.c`
inputs: a stale byte, tokens at rest under 50 ms, a make that returns a copy during the wait
gap: one copy at rest for one step reads as a make that is no longer short

## Required Fix

The wait restarts only when the make stopped being short, not at each returned copy, or the Decision states 14 s as the bound.

## Out of Scope

The 10 s bound itself (`UX-2760`).

## Acceptance Test

A relay beside a stale byte whose make returns one copy at 5 s: it competes within 11 s of its first refusal, or the Decision's bound (container).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3761`](UX-3761-a-token-waits-for-nobody-or-a-tick-grows-with-the-build-and-the-pool-runs-below-its-size.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

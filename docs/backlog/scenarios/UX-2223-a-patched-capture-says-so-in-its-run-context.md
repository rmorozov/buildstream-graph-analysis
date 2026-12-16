# UX-2223: a patched capture says so in its run context

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-2213 | **Found by:** breaker on the MVP merged head a75507c63, 2026-12-15 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Nothing in the report, the run-context jobserver block or the snapshot's capture-context marks a run as patched
(`r.json` has no key naming the patch; capture-context reads `jobserver: auto 4 seed=3`). `UX-2216`'s comparison
needs it.

## Decomposition

surfaces: the run-context jobserver block, capture-context, the report's run section
guards: a patched capture's run context carries `bst_patch: jobserver`
gap: the switch reaches the launcher only
track: bounded: one key, written where the seed is written

## Required Fix

The run context and capture-context name the patch and the BuildStream version it matched.

## Out of Scope

Rendering it on the page.

## Acceptance Test

A patched capture's run context reads `bst_patch: jobserver` and a stock one has no such key (container).

# UX-2218: casd's nested-execution pool sits outside the jobserver

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-2210 | **Found by:** Ruslan, 2026-12-15 (the BuildStream integration analysis) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

BuildStream 2.8.2 starts `buildbox-casd --jobs=builders×max-jobs` (`_context.py:743`,
`_cas/casdprocessmanager.py:108`) for actions sent through `remote-apis-socket` (recc inside a sandbox). Those
actions run beside the pool, not under it, so a project using nested recc oversubscribes past any single pool.

## Decomposition

surfaces: the launcher module (casd's argv), the recc wrapper rows of the recc lane
guards: a patched run's casd `--jobs` value
gap: a third parallelism pool
track: judgement: patch casd's `--jobs` to 1 and gate recc's local executions on tokens, or leave it and say so

## Required Fix

Decide and record: either the patch rewrites casd's `--jobs` and the recc wrapper takes a token per local action,
or the capture says when nested execution is live beside the pool.

## Out of Scope

A buildbox-casd change in C++.

## Acceptance Test

Under the patch a nested-execution element's local actions are counted by the pool, or the capture prints one line
naming the unpooled concurrency (container).

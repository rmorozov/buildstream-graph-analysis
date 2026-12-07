# UX-1981: recc counters accept a negative value and non-ASCII digits

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** brk400 on #400's caught-up head 8766f8d6, 2026-12-07 (/mnt/project-files/steward-breaker-2026-12-04/brk400/REPORT.md) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

brk400 finding 5 (p7.py): `recc.action_cache_hit:-7|c` gives hits -7, and U+0665 as the value gives hits 5. Each is published as a count. `_METRIC`'s `\d` is Unicode, and its value allows a sign.

## Decomposition

Surfaces: `tools/native_trace/recc_cost.py`. Input classes: a negative counter, Arabic-Indic and fullwidth digits, and the UX-1808 fixtures, which must not move.

## Required Fix

Compile `_METRIC` with `re.ASCII`. A negative value on a counted key is one unparsed line.

## Out of Scope

Anything outside the recc fold and its sidecar.

## Acceptance Test

Each of the three hostile values counts 0 and adds 1 unparsed, and a mutation dropping `re.ASCII` reddens it.

# UX-1686: the capacity-hint test builds its pool by hand, so it can drift from the cli's

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 192 breaker / verifiers, 2026-12-04 | **Serves:** — | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`tests/unit/test_capacity_aware_hints.py` builds the pool dict by hand in `_pool()` (line ~120). `bga/cli.py` builds the same dict itself. A key the cli adds or renames leaves the test green while it checks a shape the product no longer sends.

## Decomposition

Surfaces: `_pool` in the test; the pool construction in `bga/cli.py`. Input classes: the cli's pool with every key; a pool with a key added; a pool with a key renamed.

## Required Fix

The test takes its pool from the same constructor the cli calls, not from a hand-written dict. The hint assertions stay the same.

## Out of Scope

The hint wording. The cli's pool contents.

## Acceptance Test

Adding or renaming a key in the cli's pool construction reddens the test. A mutation of that kind reddens the guard the implementer names here.

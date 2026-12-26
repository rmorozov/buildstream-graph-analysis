# UX-1686: the capacity-hint test builds its pool by hand, so it can drift from the cli's

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 192 breaker / verifiers, 2026-12-04 | **Serves:** — | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3763; the guard is that row's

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

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3763`](UX-3763-guards-of-the-pool-and-the-process-that-cannot-fail-on-what-they-name.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): in a scratch copy renamed `configured` and `host_cpu_count` in correlate.py's constructor, ran the test.

```text
2179: ... configured_x=configured ...
2267: 'host_cpu_count_x': host_cpu_count,
tests/unit/test_capacity_aware_hints.py  14 passed
```

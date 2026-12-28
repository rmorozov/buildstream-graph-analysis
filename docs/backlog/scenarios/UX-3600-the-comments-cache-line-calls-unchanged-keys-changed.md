# UX-3600: the CI comment says "changed cache key" of elements whose key did not change

**Priority:** Medium | **Status:** 🟢 Done | **Found by:** round 309's verifier, 2026-12-25 | **Serves:** R1, R3 | **Topic:** cli | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_comment_says_which_cache_keys_moved.py`

## Motivation

`_cache_line` in `bga/report/ci_comment.py` reads `churned_count`, the elements rebuilt with an **unchanged** key, and calls them changed. With one element
re-keyed and none churned it says the opposite of the line that `UX-3425` puts above it:

```text
the one timed element with a new cache key took 98% longer than the unchanged ones predict (63% to 132% longer with noise), 10.4s in all.
**Cache** — no element changed its cache key; 16 rebuilt in both runs, so the rebuild is the cache's retention, not this change.
```

## Decomposition

surfaces: `_cache_line` in `bga/report/ci_comment.py`
inputs: keys moved and none churned; churned and none moved; neither
journey: R1 reads the comment under a red gate
gap: one word for two opposite facts

## Required Fix

The line counts `changed_keys` as changed, and says apart what was rebuilt with an unchanged key.

## Out of Scope

The text report, which already says it right.

## Acceptance Test

One key moved and sixteen unchanged elements rebuilt: the line says one changed; reading `churned_count` for it reddens it.

## Outcome (round 309, 2026-12-25)

The same pair now: `**Cache** — 1 element changed cache key between the two runs; 16 with an unchanged key rebuilt in both runs, which is the cache's
retention, not this change.`

`python3 -m pytest -q tests/unit/test_the_comment_says_which_cache_keys_moved.py`: 3 passed.

| mutation | failed |
|---|---|
| `churned_count` read as the changed ones | 2 |
| the churned part left out | 1 |

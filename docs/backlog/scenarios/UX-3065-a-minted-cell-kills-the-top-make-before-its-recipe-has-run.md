# UX-3065: a minted-pool cell kills the top make before the recipe it reads has run

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2555 | **Found by:** CI's loaded repeats on PR 485, 2026-12-23 | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_minted_pools_books_hold_under_every_fault.py`

## Motivation

`new-tests (3)` on b527e0555, one of 2,687: `4.3-wrap at soft 761, top-SIGKILL` reads `work/at700`, which its `sub` recipe writes,
and found no file. `UX-2555`'s clock waits until every target of a kill is up. The target here is the top make, up at once; on a
loaded host 0.5 s later it had not started the recipe.

## Required Fix

A kill of the top make waits for its sub-make too.

## Out of Scope

The chain shapes, whose cells read no file of a recipe's.

## Acceptance Test

With `X := $(shell sleep 1)` at the top of `in.mk`, the two cells pass; without the wait both miss `at700`.

## Outcome (session, 2026-12-23)

**Premise:** held. The same error, made certain by a top make that takes a second to parse:

```text
$ pytest tests/unit/test_a_minted_pools_books_hold_under_every_fault.py -k "soft and 761"   (X := $(shell sleep 1) in in.mk)
without the wait   2 failed    FileNotFoundError: .../work/at700
with it            2 passed
```

### After

The schedule of a `top` kill in the `nested` and `wrap` shapes opens with a SIGCONT to `in2.mk`'s make, which `_late` waits for and
which does nothing to a running process.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| M1 | the wait removed, the top make slow | both `soft 761` cells |

### Deviation from the Required Fix

None.

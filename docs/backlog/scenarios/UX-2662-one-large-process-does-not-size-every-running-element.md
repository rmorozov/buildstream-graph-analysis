# UX-2662: one large process sizes every running element's job

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-2610 | **Found by:** the full-project readiness read (2026-12-22), from the code; reproduced in round 249 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_the_patched_pool_fits_the_memory.py

## Motivation

The gate takes the largest process of any live element as the size of every job. Each other live element runs a job of
its own, which is not the large one's. 16 live builds, 118 GiB available, one with a 6 GiB finished link and 15 with
1 GiB compiles, ceiling 32 (`repro.py` case D): the widest pool `over` allows is 5 of 31, and with `UX-2610` alone 20.

## Decomposition

surfaces: `tools/jobserver/memory.py` (the sum in `withhold` and `over`)
guards: one 6 GiB element among 15 small ones; large jobs one after another
gap: one size for every job
track: one Decision with `UX-2610`, round 249

## Required Fix

Under the patch a withdraw of a held token counts the jobs seen running at one tick at their own sizes, and everything outside the pool in full. An add still sizes every job at the largest, but only `pool + 2` of them and the reserve.

## Out of Scope

A stock run (`UX-2610`, pass 2). Predicting which element a token goes to; counting how many large processes an element has shown.

## Acceptance Test

Case D keeps 31 held tokens; mutation: size every job of a withdraw at the largest (container).

## Outcome (round 249, 2026-12-22) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

```text
main   D 6 GiB link + 15 x 1 GiB, 118 GiB   fit 5
v11    D                                     fit 31 held, 20 unread
```

One large job on 118 GiB keeps 16.0 builds in every case of the breaker's drivers.

### Mutations verified red and reverted (5)

| # | mutation | reddened |
|---|---|---|
| D | whatever the pool | `test_a_full_memory_is_remembered_for_a_minute` and 1 more |
| U | outside the pool left out | `test_an_element_off_the_jobserver_does_not_hide_a_short_memory` and 1 more |
| N | free memory not asked for an add | `test_an_element_wider_than_its_tokens_gets_no_more` and 1 more |
| O | an add ignores _short | `test_no_add_is_one_the_next_tick_withdraws` and 1 more |
| R | nothing live forgets | `test_a_tick_with_nothing_live_does_not_forget` |

### Deviation from the Required Fix

An add still sizes every job at the largest: sizing it by element passed the memory where main holds (pass 1, High 1).

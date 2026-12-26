# UX-2052: five guard gaps from round 213: a pid guard with no cell, a silent 701 fallback, a stall cell, a timing-sensitive chain walk, a wording-only check

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 213, lane B close brief | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_an_end_closes_only_the_process_it_names.py

## Motivation

Five guards do not redden on the defect they name: `close()`'s pid guard has no reddening cell; UX-1942's soft 701
with another process on fd 700 falls back silently in the doctor; no chain-wrap cell stalls the holder across top's
stop; the chain walk is timing-sensitive (3 of 6 early `-k chain` runs failed in different cells, 14 later passed);
`cannot_start_says_so` checks wording only.

## Decomposition

surfaces: test files for close(), the doctor, the chain walk
guards: the five named cells
gap: five guards without a mutation that reddens them
track: judgement - each guard is written and mutated, and the timing one is made deterministic first

## Required Fix

Each of the five gets a cell that a mutation of its defect reddens. The chain walk's timing is fixed before its cells
count as evidence.

Also, from the round 213 review of the fixes: `died()`'s in-place `r_write` before the drain is unguarded. An unguarded
`died()` at its current position passes 9 of 9, because the drain eats the bytes; two things go unseen: a sibling
reading them before the drain, and `/proc/self/fd` failing, so no drain runs. Guard both. Separately, the chain-wrap
R1-held cell reddens under the FIONREAD-restore mutation only when run serially.

## Out of Scope

Out of scope: the defects the guards name; those are other rows.

## Acceptance Test

`python3 -m pytest tests/unit/test_an_end_closes_only_the_process_it_names.py -q` passes, and each new cell reddens
under its own mutation. Mutation: close()'s pid guard removed (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3763`](UX-3763-guards-of-the-pool-and-the-process-that-cannot-fail-on-what-they-name.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): scratch copy: removed close()'s pid guard (jsgate.c:1374), ran test_a_make_that_mints_its_own_pool_is_fed_from_ours.py. Outcome is empty; the other four gaps were not mutated (a chain-wrap 'R1 held across top's stop' cell now exists).

```text
1374:    if (fd < 0) /*MUT*/
170 passed in 223.44s
```

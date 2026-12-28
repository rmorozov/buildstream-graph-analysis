# UX-2661: a pool over its memory is not seen while the big process still runs

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-2610 | **Found by:** the full-project readiness read (2026-12-22), from the code; reproduced in round 249 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_the_patched_pool_fits_the_memory.py

## Motivation

`MemoryGate._measure` returns `None` while any live process is above its element's finished peak, and `over` reads that as
"fits". So during the first run of a big process, the one time it is largest and unknown, the pool is never found over
its memory. 16 live builds, 2 GiB available, one unfinished process at 30 GiB, pool 31 (`repro.py` case C):

```text
over(31) -> False   rss unsettled e0.bst live 32212254720>finished 1073741824
```

## Decomposition

surfaces: `tools/jobserver/memory.py` (`_measure`, `over`)
guards: an unfinished job whose size now does not fit; one that fits however it is guessed
gap: an unknown peak hides a known lower bound
track: one Decision with `UX-2610`, round 249

## Required Fix

Under the patch `over` counts an unsettled job at what it holds now: the least its peak can be. A guess never withdraws.

## Out of Scope

What an unsettled job may be lent (`UX-2664`). A stock run, whose sum multiplies that job by every token (`UX-2610`, pass 2).

## Acceptance Test

Case C reads over; mutation: return early on an unsettled job (container).

## Outcome (round 249, 2026-12-22) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

```text
main   C 30 GiB unfinished, 2 GiB free, pool 31   over False
v11    C                                          over True
```

An unfinished job counts at what it holds now, in the tick's `rest`; no guess of its end withdraws.

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| C | unsettled hides over | `test_an_element_off_the_jobserver_does_not_hide_a_short_memory` and 2 more |
| L | no margin | `test_a_full_memory_is_remembered_for_a_minute` and 9 more |
| M | margin is the largest job | `test_a_full_memory_is_remembered_for_a_minute` and 1 more |

### Deviation from the Required Fix

None.

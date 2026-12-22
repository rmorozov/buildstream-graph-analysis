# UX-2660: an over-memory patched pool never asks the scheduler for a token

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-2610 | **Found by:** the full-project readiness read (2026-12-22), from the code; reproduced in round 249 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_the_patched_pool_fits_the_memory.py

## Motivation

`_withdraw_over_width` (`UX-1339`) only reads an unread vault token. Under `--bst-patch jobserver` with builds waiting,
bst's scheduler holds every token, so the vault reads 0 and a pool whose jobs do not fit the memory never shrinks. The
CPU and memory-pressure withdraws post a ticket there (`UX-2221`); this one does not. Eight ticks of the real
`PoolController`, 16 live builds of 1 GiB, 0.5 GiB available, pool 31, every token held (`repro.py` case B):

```text
pool 31 -> 31   {('hold', 'in_band')}   tickets posted 0
```

## Decomposition

surfaces: `tools/jobserver/controller.py` (`_withdraw_over_width`, `tick`, `_count_move`), `docs/design/jobserver-protocol.md`
guards: the real `TokenResources` holding every token, over memory: the pool follows down to the width that fits
gap: the memory withdraw is vault-only
track: one Decision with `UX-2610`, round 249

## Required Fix

An over-width tick whose vault read is empty posts the withdraw ticket, on sizes read together, never on a guess; an unread token goes on main's sum as before (`UX-2610`'s Decision).

## Out of Scope

A stock run, which has no ticket; preempting a running build.

## Acceptance Test

The real scheduler's pool falls to the width that fits and stops there, and one large job takes no token; mutations: drop the post; forget what ran a tick ago (container).

## Outcome (round 249, 2026-12-22) — 🟢 Done

**Premise:** held: 0 tickets on main at every tick.

### The gap and the close, measured

```text
main   B 16 live, 0.5 GiB free, scheduler holds all   31, hold in_band                  tickets 0
v11    B                                              31, withdraw_held rss_over_width  tickets 1
```

In the real builds of `UX-2610`'s Outcome all four size withdraws came `from: ticket`, 14.2 to 26.9 s in, and both pools came back to 3.

### Mutations verified red and reverted (6)

| # | mutation | reddened |
|---|---|---|
| B | no post | `test_an_over_memory_pool_posts_one_ticket` and 1 more |
| G | booking not counted | `test_the_patched_pool_follows_down_to_the_width_that_fits` |
| K | not remembered | `test_an_element_off_the_jobserver_does_not_hide_a_short_memory` and 5 more |
| J | never forgotten | `test_a_full_memory_is_remembered_for_a_minute` and 1 more |
| V | a shortage is remembered whoever made it (v3) | `test_a_full_memory_is_remembered_for_a_minute` and 3 more |
| Z | every tick kept (v4) | `test_workers_that_share_memory_are_no_shortage` |

### Deviation from the Required Fix

The size that posts a ticket is what ran together at a short tick of the last 60 s, not the finished peaks the row began with (passes 1 to 4).

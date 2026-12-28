# UX-4180: a test signals make while it starts a job, and make aborts

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** main's CI run 52271133577 on `acd1462e9`, `test (3.11)`, 2026-12-28; the merge steward's ninth hand-over | **Serves:** the merge steward | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Flake:** `tests/unit/test_a_wrapped_make_ends_as_it_does_with_no_pool.py`

**Guard:** `tests/unit/test_a_wrapped_make_ends_as_it_does_with_no_pool.py`

## Motivation

`test_a_make_left_beside_the_pool_keeps_both[4.2.1]` wants a make that a SIGTERM ends, and read SIGABRT: a glibc malloc assertion. `_up` sent the signal as soon as the pool's last token was out, and make may
still be starting that token's job then. Make's handler reaps and frees, so a signal that lands inside malloc enters malloc again.

The same makes with no wrapper and no gate, 3,000 each, signalled at that moment (`docs/audits/data/round-346/signal_a_starting_make.py old 3000`):

```text
make    ends                       make at the signal
4.2.1   2975 SIGTERM, 25 SIGABRT   2575 asleep, 425 not
4.3     2970 SIGTERM, 30 SIGABRT   2507 asleep, 493 not
4.4.1   2967 SIGTERM, 33 SIGABRT   2519 asleep, 481 not
```

## Decomposition

surfaces: `tests/unit/test_a_wrapped_make_ends_as_it_does_with_no_pool.py` (`_up`)
inputs: each make; a job that is slow to start; `deaf` jobs, which already wait
track: judgement: when a make may be signalled

## Required Fix

The signal is sent once all four jobs run and make sleeps.

## Out of Scope

Make itself: a user's Ctrl-C at such a moment ends it by SIGABRT, with bga or without.

## Acceptance Test

With jobs that are slow to start, `_up` returns once all four run. The plain makes, signalled then, end by SIGTERM every time. Mutation: the pool's emptiness alone.

## Outcome (round 346, 2026-12-28) — 🟢 Done

**Premise:** held. The abort is make's own: 88 of 9,000 with none of our code. The hand-over's rate was lower (1 in 1,500 for 4.4.1): its script waited up to a millisecond before the signal.

`_waits` holds each signalled make until four jobs have written their line and `/proc/PID/stat` says `S`. The two `deaf` tests waited for the jobs alone, and use it too.

### After

The same script with `new` (16 at once, 4 cores):

```text
make    ends           make at the signal
4.2.1   3000 SIGTERM   3000 asleep
4.3     3000 SIGTERM   3000 asleep
4.4.1   3000 SIGTERM   3000 asleep
```

The file: 57 passed, four times.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| K1 | the pool's emptiness alone | 3 failed (one a make) |

Not held by a cell: the sleep itself, without the four jobs. The gap between the last job's first line and make's own sleep is microseconds.

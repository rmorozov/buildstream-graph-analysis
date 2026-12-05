# UX-1730: walk seed 2356 sums the books one token past the pool

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1640` | **Found by:** round 196's walk past seed 1000, after `UX-1643` | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_refund_books_each_write_before_the_next_can_raise.py` (UX-1650's, which pins seeds 2356 and 2357)

## Motivation

The `UX-1640` walk is green over seeds 0-999; past them, one seed reds on `main` as it does on round 196's branch:

```text
$ python3 -m tests.jobserver_harness 2356 2357   # at 02686548, and at round 196's head
2356 Violation: books {'V': 3, 'P': 0, 'H': 0, 'U': 3, 'D': 0, 'O': 0, 'X': 4, 'MS': 0} sum to 10, pool 9
1 red of 1
```

Seeds 1000-1750, 2500-4000: 0 red. Either the actors hold a token twice (`U` 3 beside `X` 4) or the harness books one
twice; which is unread.

## Decomposition

surfaces: `tests/jobserver_harness.py` (`books`, `_die`, `kill_shim`), the actor whose step the seed faults
guards: seed 2356 as a pin, then the walk
gap: a schedule where `U + X` counts one token more than the pool holds
track: judgement

Steward, 2026-12-05: seed 2356 is green on #381's head fc97c9aab and on the merged 381+382 tree, red on main
02686548f and on #382 alone - `UX-1650`'s seed; close as its duplicate once #381 lands.

## Required Fix

Read seed 2356's schedule to the step where the sum first passes the pool; fix the actor if a token is held twice,
the harness's books if it counts one twice.

## Out of Scope

Widening the walk's default seed range.

## Acceptance Test

Seed 2356 passes, and a sweep of seeds 0-4000 is 0 red.

## Outcome (round 202, 2026-12-05) — 🟢 Done

**Premise:** held, and already closed: seed 2356 is `UX-1650`'s seed, fixed and pinned there. This row closes as its duplicate.

### The gap, measured

```text
$ python3 -m tests.jobserver_harness 2356 2357      # at 02686548
2356 Violation: books {'V': 3, 'P': 0, 'H': 0, 'U': 3, 'D': 0, 'O': 0, 'X': 4, 'MS': 0} sum to 10, pool 9
$ git bisect run ... 973fd4d6 02686548              # terms red/green, the same replay
17e292fc260faebb80ee56b121decfce3f37089d is the first green commit   # UX-1650: book each landed refund write
```

`_send_home` booked a short `_put_tokens` write only after the next write, so an interrupt between the two left `U`
counting a token the vault already held: an actor-side defect, not the harness counting one twice.

### After

```text
$ python3 -m tests.jobserver_harness 2356 2357      # main 973fd4d6
0 red of 1
$ python3 -m tests.jobserver_harness 0 4001         # main 973fd4d6
0 red of 4001
```

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | `git show 6451a932a 17e292fc2 -- tools/jobserver/_io.py \| git apply -R` (both `UX-1650` commits) | seed 2356, `sum to 10, pool 9`; 1 red of 1 |

Reverting `6451a932a` alone keeps 2356 green: the per-write booking of `17e292fc2` is what closes this seed.

### Deviation from the Required Fix

None: the fix and its pin are `UX-1650`'s; this row adds no code.


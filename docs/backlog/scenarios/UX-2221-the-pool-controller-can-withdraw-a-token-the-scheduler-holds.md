# UX-2221: the PoolController can withdraw a token the patched scheduler holds

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2213 | **Found by:** breaker on the MVP merged head a75507c63, 2026-12-15 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_pending_withdraw_takes_the_schedulers_next_release.py

## Motivation

A scheduler release hands its token to the same iteration's harvest, so it never reaches the vault while an element
is ready: 40 consecutive `withdraw_held busy_over` ticks with the pool at 2 (`run.sh w0 --jobserver-capacity 1`).
`UX-2211`'s Proof ("only the PoolController moves the pool afterwards, under its gates") holds for clients only.

## Decomposition

surfaces: `tools/jobserver/bst_scheduler.py` settle, the PoolController's withdraw
guards: a withdraw requested while bst holds lowers the scheduler's held count within one release
gap: settle keeps tokens for the next harvest without asking the controller
track: judgement: settle writes back when a withdraw is pending, or the controller reads the scheduler's holds

## Required Fix

A pending withdraw takes the scheduler's next released token before harvest does: the withdraw ticket of
`UX-2140`'s Decision (one Decision for both rows, round 231), the second of its two commits.

## Out of Scope

Preempting a running build.

## Acceptance Test

Under `--jobserver-capacity 1` with 16 ready CPU builds, the scheduler's held count follows the pool down within
one release (container).

## Outcome (round 231, 2026-12-19) — 🟢 Done

**Premise:** held — a pending withdraw posts one ticket the scheduler's next release takes before harvest, so the held
count follows the pool down.

### The gap, measured

Filed on the MVP merged head a75507c63 (Motivation, as recorded at filing):

```text
run.sh w0 --jobserver-capacity 1
withdraw_held busy_over  x40 consecutive ticks, pool at 2
```

Those 40 ticks are the bug: the pool asked for its token back and the scheduler kept it through every harvest.

### After

Guard: `tests/unit/test_a_pending_withdraw_takes_the_schedulers_next_release.py`, on the real `TokenResources` in a
MiniBst on a real asyncio loop over real FIFOs (capacity 1, ceiling 3, 16 ready CPU builds). Run by the closer on
head 8278d16c2:

```text
python3 -m pytest -q -n 0 tests/unit/test_a_pending_withdraw_takes_the_schedulers_next_release.py \
  tests/unit/test_the_pool_withdraws_only_its_own_share_of_cpu_pressure.py
102 passed in 33.24s
```

The acceptance reading the guard asserts: held 2 -> 1 -> 0 at the first release after each post, while the pool goes
2 -> 1 -> 0.

### Mutations verified red and reverted (11)

The implementer's final run on the committed state (transcript `a74295540ac644379`, `mut.py` per mutation, pytest
`failed, passed` counts; each mutation reverted after its run):

| # | mutation | reddened |
|---|---|---|
| M15 | the reason text drops the spent share | 1 |
| M16 | the write gate posts for a row with `from` | 1 |
| M17 | the controller's thread-alive check forced off | 1 |
| M18 | the scheduler never honours a waiting ticket (`_ticket_waiting` forced false) | 6 |
| M19 | the ticket read counts `_readable` instead of the byte | 30 |
| M20 | `_home_one` spends a ticket before harvest, the opposite direction | 3 |
| M21 | a CPU cause posts on an unknown own (guard removed) | 1 |
| M22 | the patch env drops `BGA_BST_PATCH_TICKETS` | 1 |
| M23 | the tickets FIFO is made outside the scratch dir | 1 |
| H1 | harness books drop `books["W"]` | 2 |
| H2 | harness in-flight drops the ticket | 1 |

A1 is M18 (the defect: a waiting withdraw ignored by the scheduler); A2 is M19 (the ticket read, the opposite
direction: a spurious ticket). The earlier M1-M14 ran against the controller and memory guards, and are the
`UX-2140` table, not repeated here.

No guard of this item's own was found not to discriminate: every mutation above reddened.

### Deviation from the Required Fix

Acceptance says "(container)". The guard runs the real `bst_scheduler.TokenResources` in a MiniBst over real FIFOs;
the container reading was made after the PR's first Codex pass (P1: the reading was owed), on head 8880ab7ba, BuildStream
2.8.2 + bwrap, 4 CPUs, examples/13-mixed-graph (25 elements ready at once), `--builders 32`:

```text
bga capture run --jobserver auto --jobserver-capacity 1 --bst-patch jobserver . cap1.json -- bst --builders 32 build all.bst
pool_series  2 -> 1 -> 0 at +0.25 s, +0.50 s; 0 to the end   withdraw busy_over 2, withdraw_held 0
builds 27, at most 1 at once (bst's own START/SUCCESS spans)  wall 449.6 s   conservation balanced
--jobserver-capacity 2 --jobserver-seed 3:  pool 3 -> 2 -> 1, builds 27, at most 2 at once, wall 218.1 s, balanced
```

The held count follows the pool: past bst's floating slot the scheduler holds exactly the pool. On a real bst the
withdraw landed before bst's first harvest, so no ticket was spent (0 `from: ticket` rows in capacity 2's raw ledger,
read before teardown); the ticket path itself stays the guard's. The arms' own `tickets` count reads a key the report
dropped (`UX-2356`). The filing's 40 `withdraw_held` ticks read 0 here.

```text
make push-check: not run by the closer; the push gate is the session's step 7 (fixing guide 7a)
CI on the pull request: not yet run
```

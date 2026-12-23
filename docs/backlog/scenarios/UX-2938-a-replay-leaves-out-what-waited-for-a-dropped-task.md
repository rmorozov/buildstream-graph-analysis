# UX-2938: a replay leaves out the builds that waited for a dropped task

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Codex on #482, in #470's `bga/slot_saving.py`, 2026-12-23 | **Serves:** R2, R3 | **Topic:** analysis | **Area:** bga | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_dropped_task_leaves_its_successors_in_the_replay.py`

## Motivation

Normalization drops a task whose trace says it ended before what it waited for. The tasks that waited for the dropped one kept
it as a dependency, so `ReplayScheduler.replay` never started them, and the shorter makespan was published as the run's.

## Decomposition

surfaces: `bga/replay/scheduler.py`, `bga/slot_saving.py`
inputs: a run with one dropped task that another waited for, and the same run whole
journey: `bga analyze` and `bga whatif` on a capture with an ordering violation
gap: `t_c`, the sweep and every what-if read a run with builds missing

## Required Fix

A dependency on a task the replay does not hold is no wait, in the scheduler, so every caller of `replay` gets it. A slot
price and ranking are withheld, because the dropped task's own work is in neither replay.

## Out of Scope

What normalization drops, and pricing the dropped task's work.

## Acceptance Test

On a run with one dropped task every task left is scheduled and no slot price is printed; the same run whole has one.
Keeping the wait, or the price, reddens its case.

## Outcome (round 264, 2026-12-23)

On the guard's run, two builders full for 110 s with `mid.bst` dropped and `last.bst` waiting for it:

```text
          tasks in the replay   scheduled   t_c
before    22                    21          110 s, under the run's own lower bound of 115 s
after     22                    22          120 s, the recorded length
```

`python3 -m pytest -q -n0 tests/unit/test_a_dropped_task_leaves_its_successors_in_the_replay.py` prints `4 passed`:

| mutation | output |
|---|---|
| the scheduler waits for the dropped task | 1 failed: 21 of 22 scheduled |
| the slot price ignores the drop | 1 failed: a ranking and a price on the run with one dropped |

Every call of `replay` in `bga/` goes through `ReplayScheduler`, so none needs a check of its own.

The proposed edges read the same replay: `edge_whatif.UNSOUND` no longer names a dependency outside the run, since the
replay and the longest chain now both pass over it. Over 3,000 random runs with a dropped task or none, the bound listed
what replaying every candidate lists (3,000 of 3,000), in `test_a_dropped_task_leaves_the_bound_sound`'s two shapes too.

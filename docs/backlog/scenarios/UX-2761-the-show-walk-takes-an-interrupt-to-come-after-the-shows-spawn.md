# UX-2761: the show walk takes an interrupt to come after the show's spawn

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** PR 472's CI at `007834542`, suite (1), 2026-12-23 | **Serves:** a session reading a red run | **Topic:** guards | **Area:** tests | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_jobserver_arm_execs_bst_beside_its_show.py`

## Motivation

`test_a_seeded_walk_holds_the_invariant[2]` redded on a diff that touches neither it nor `tools/bst_show_beside.py`:

```text
test_a_jobserver_arm_execs_bst_beside_its_show.py:750: in _walk_one
AttributeError: 'NoneType' object has no attribute 'returncode'
```

`ShowBeside._end` lets no show begin once a stop is under way. On a loaded host the interrupt comes before the thread has
spawned one, `proc` stays `None`, and the walk reads its `returncode`.

## Decomposition

surfaces: `_walk_one` in the guard's file
input classes: the stop before the spawn; after it
gap: the first order had no cell, only a loaded runner
track: mechanical

## Required Fix

The walk accepts a stop that came before the spawn, and that order is a cell of its own.

## Out of Scope

`ShowBeside`: refusing the late spawn is what it promises.

## Acceptance Test

The late spawn is forced, without a sleep, for each outcome and each place of the shim; the old assertion reds on it.

## Outcome

`_walk_one(late=True)` holds the thread's spawn until the stop has begun: 10 cells, one per outcome and place of the shim.

| mutation | reddened |
|---|---|
| the old assertion | 10 of 10, with CI's `AttributeError` |
| a show may begin after the stop | 10 of 10 |

**Deviation:** none.

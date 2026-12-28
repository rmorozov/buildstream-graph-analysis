# UX-2762: the show walk reads the thread's last bytecode as unfinished work

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2761 | **Found by:** the steward, main's CI at `f09e5fe24`, test (3.13), 2026-12-23 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_jobserver_arm_execs_bst_beside_its_show.py`

## Motivation

`test_a_seeded_walk_holds_the_invariant[0]` redded on a tree whose diff touches neither the test nor `ShowBeside`:

```text
AssertionError: ('before', 'ok', 'join')
  where True = <Thread(bga-show-beside, started daemon)>.is_alive()
```

`ShowBeside.stop` waits for `_done`, which the thread sets as its last statement, and never joins it: an interrupt in
`Thread.join` can strand its lock. A loaded host runs the check between that statement and the thread's end.

## Decomposition

surfaces: the guard's two checks of `_thread.is_alive()` after a `stop`
input classes: the thread gone when `stop` returns; its work over but the thread still there; its work not over
gap: the check could not tell the second from the third
track: mechanical

## Required Fix

After a `stop` the checks read `_done`, then join the thread with a bound. The second class is a cell of its own.

## Out of Scope

`ShowBeside`: the thread has nothing left to do once `_done` is set.

## Acceptance Test

A thread that lingers 0.2 s after `_done` passes, and reds without the join; a `stop` that does not wait still reds.

## Outcome

`_thread_ends` asserts `_done` as `stop` returns, which the old check did not, then joins for at most 5 s.

| mutation | reddened |
|---|---|
| no join, as before | 3 of 16 |
| `stop` does not wait for the thread | 10 of 16 |

```text
$ F=tests/unit/test_a_jobserver_arm_execs_bst_beside_its_show.py
$ python3 -m pytest -q -n4 $F -k "seeded_walk or last_bytecode or before_the_spawn"
16 passed in 3.08s

$ sed -i 's/^    beside._thread.join(5)$/    pass/' $F                                         # no join, as before
3 failed, 13 passed in 3.14s
AssertionError: ('before', 'ok', 'join')        main's own message; and the same for 'spawn' and 'wait'

$ sed -i 's/^            self._wait_done(GRACE_S \* 2)$/            pass/' tools/bst_show_beside.py    # stop does not wait
10 failed, 6 passed in 6.86s                    11 failed in an earlier run: some cells win the race
AssertionError: stop returned before the thread had finished its work
```

**Deviation:** none.

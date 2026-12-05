# UX-1701: a SIGINT burst before pool stop can leave the child running with no stop row

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the round-193 breaker, a suspect (`poolstorm5.py`, `poolchild5.py`, /mnt/project-files/round-193-breaker/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** test_an_interrupt_at_any_check_point_in_pool_stop_still_ends_it.py

## Motivation

`poolstorm5.py <dir> 200 193` sends 2-60 real SIGINTs to a child spinning in `while True` with a live `Pool`, and
expects `pool.stop()` in the child's `finally`. The breaker read 5 hung of 200, three of them (t50, t140, t158) with
controller `hold` rows until the 20 s kill and no stop at all. Measured the same way on main 02686548 and on round
193's branch, one after the other: 1 hung of 200 each, so the class predates round 193. Reruns under a
`faulthandler` dump at 8 s (`poolstorm6.py`) hung 0 of 260, so no stack exists yet, and the child's stderr is
discarded. The child harness itself is not ruled out.

## Decomposition

surfaces: the child's `try`/`finally` in `poolchild5.py`; `Pool.stop` and `_teardown_signals` in `tools/jobserver/`
guards: a SIGINT burst landing as the build loop is entered, and while `pool.stop()` is entered
gap: a hang with no stop row has no witness; stderr and a stack are both missing
track: judgement — first a stack (faulthandler on SIGALRM, stderr kept), then which side owns it

## Decision

The architect's, round 202, 2026-12-05, on main 973fd4d6.

```text
Route:     first a stack: poolstorm5 with each child's stderr kept and `faulthandler.register(SIGUSR2,
           all_threads=True)`, USR2 at 15 s then kill, 600 trials. Expected (reproduced by injection, strand.py): a
           raise forwarded at the end of `Event.set`'s lock acquire strands the lock and `_completed(worker._stop.set)`
           deadlocks (bpo-29988). If confirmed: `_step` sets `worker._stop` before `interrupts.step()`, where `_on`
           records, and each worker's `stop()` sets it only if `not is_set()`.
Rejected:  an eventfd stop flag (touches every `_run_guarded` wait, leaves `broker.stop`'s `_done_lock`); narrowing
           `step()` to the joins (couples each worker to the guard).
Files:     tools/jobserver/shutdown.py, admission.py, broker.py, controller.py;
           tests/unit/test_an_interrupt_at_any_check_point_in_pool_stop_still_ends_it.py (on tests/checkpoint_walk.py)
Guard:     a real Pool stopped on the main thread, one run per check-point site the stop reaches, injected at its first
           hit, 10 s bound: stop returns and each worker leaves a final or an error row.
Mutation:  drop the `_stop.set` before the step - red; fixed once the stack confirms the cause.
Class:     product
Invariant: liveness: every Pool.stop on the main thread ends within its bound; no lock taken inside a step survives
           an interrupt.
Split:     third commit. If the stack shows the harness (an interrupt escaping poolchild5 between `ready` and its
           `try`), fix the harness, rerun 600, close with the stack pasted; the mutation is the harness's old order.
```

## Required Fix

Capture a hung child's stack, then either fix the pool so a stop always starts and ends, or show that the harness
hangs and correct the harness.

## Out of Scope

Children that die before their copy (a KeyboardInterrupt past the child's own `finally`), and `UX-1649`.

## Acceptance Test

`poolstorm5.py <dir> 600 193`, with the hang's stack kept: 0 hung. Mutation: chosen once the cause is known.

## Outcome (round 202, 2026-12-05) — 🟢 Done

**Premise:** held, and the side is the pool's: a stranded `Event` lock, bpo-29988, the field hang re-observed.

### The gap, measured

```text
$ R=/mnt/project-files/round-202-breaker/teardown      # README.txt there; ROOT is the tree under test
$ mkdir D; python3 -I $R/poolstorm7.py D 600 193 <UX-1700's tip>   # child stderr kept, SIGUSR2 stack at 15 s, then kill; nice 10
{'ok': 556, 'child died before its copy': 40, 'hung': 4, 'no broker verdict, no reason; begun={}': 1, 'no broker verdict, no reason; begun=None': 3} hung trials [77, 100, 223, 587]
$ awk '/Current thread/,0' D/t77/stderr      # t100, t223, t587: the same five frames
  File "/usr/local/lib/python3.13/threading.py", line 304 in __enter__
  File "/usr/local/lib/python3.13/threading.py", line 627 in set
  File ".../tools/jobserver/shutdown.py", line 133 in _completed
  File ".../tools/jobserver/shutdown.py", line 196 in _stop_each
  File ".../tools/jobserver/shutdown.py", line 175 in stop
$ python3 -I $R/strand.py <UX-1700's tip> D       # the strand injected at Condition.__enter__: hangs in the same frames
$ python3 -m pytest -q tests/unit/test_an_interrupt_at_any_check_point_in_pool_stop_still_ends_it.py   # UX-1700's tip
E     point 101 Condition.__enter__ threading.py:44 hit 1
E     Timeout (0:00:10)!
E       File "/usr/local/lib/python3.13/threading.py", line 304 in __enter__ ... line 627 in set ... line 133 in _completed
1 failed in 12.93s
```

A SIGINT forwarded inside a step at the end of `Event.set`'s lock acquire (`Condition.__enter__`, offset 44)
leaves the lock held; `_stop_each`'s `_completed(worker._stop.set)` then waits on it forever.

### After

```text
$ python3 -I $R/poolstorm7.py D 600 193 <this commit>
{'ok': 567, 'child died before its copy': 27, 'no broker verdict, no reason; begun=None': 4, 'no broker verdict, no reason; begun={}': 2} hung trials []
$ python3 -I $R/strand.py <this commit> D          # returns
$ python3 -m pytest -q tests/unit/test_an_interrupt_at_any_check_point_in_pool_stop_still_ends_it.py
3.12.3: 1 passed in 15.4s    3.13.18: 1 passed in 13.2s (670 points, 667 landed)    3.14.6: 1 passed in 21.9s
```

`_step` sets `worker._stop` before `interrupts.step()`, where `_on` records; each worker's `stop()` sets it only
if `not is_set()`, so no `Event.set` runs inside a step. The guard lands a SIGINT (second-thread mode) at each
check point a real `Pool.stop` passes, found again by (site, k-th hit), on a fresh pool per point: stop and
`__exit__` end inside 10 s (`faulthandler.dump_traceback_later`); a loop whose step began has its final or error
row when the stop returns, read before `__exit__`, and every loop has one after it. The 6 "no broker verdict"
trials are the harness's: `poolchild7.py` copies the ledger after a stop cut before its first step and before
`Pool.__exit__`, which writes those rows.

### Mutations verified red and reverted (5)

| # | mutation | reddened |
|---|---|---|
| P1 | drop `worker._stop.set()` before the step | 1 of 1 (hang, `_completed`), 12.7 s |
| P2a | `AdmissionBroker.stop` sets `_stop` unconditionally | 1 of 1, 16.2 s |
| P2b | `Broker.stop` the same | 1 of 1 (point 352 `Condition.__enter__:44` hit 4), 15.7 s |
| P2c | `PoolController.stop` the same | 1 of 1, 18.7 s |
| R6 | `_step`'s `late = _completed(self._record, ...)` -> `late = None` | 1 of 1 (rows only from `__exit__`), 15.8 s |

Landing at each site's first hit only (270 sites) passed P2a-c: the step's own `set` is the same site, hit first
outside the step; per (site, k) fixed it. R6 survived while the rows were read after `__exit__` alone.
`test_each_breaker_find_replays_under_the_harness.py::test_1535_...stops_the_worker` injected at the
controller's own `_stop.set()`, which no longer runs; its first interrupt moved to the controller's join. It
reddens with `_completed(worker._stop.set)` replaced by one bare `set()`, and not with `_completed`'s retry cut
to `range(1)`: here that retry is dead on its path, since `_stop` is set before the step and a second set
outside the step meets a recorder, not a raise. It still runs when the pre-step set itself is cut (the guard
not yet owned); `range(1)` reddens three tests there - `..._error_rows_append_leaves_the_rows_to_the_next_stop`,
`..._inside_close_leaves_no_fifo_fd_open`, `..._in_stops_handler_still_stops_the_worker`.

### Deviation from the Required Fix

None: the pool side, as the stack showed. The guard lands per check point rather than per site (above).

```text
$ python3 -m pytest -n 2 -q <108 files naming tools.jobserver, its harness or the walk, + the skip-reason and context-map guards: 110>
2002 passed, 4 warnings in 422.21s
```

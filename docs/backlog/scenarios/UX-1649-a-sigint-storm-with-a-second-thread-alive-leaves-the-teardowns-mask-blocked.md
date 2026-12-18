# UX-1649: a SIGINT storm with a second thread alive leaves the teardown's mask blocked

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1535` | **Found by:** the round-186 breaker, pass 6 (`restore5.py`, `restore6.py`, /mnt/project-files/round-186-breaker/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** test_an_interrupt_at_any_check_point_leaves_the_teardowns_mask_and_handlers.py

## Motivation

`_teardown_signals` blocks SIGINT, SIGTERM and SIGHUP on the main thread while it swaps the handlers. A signal the
kernel hands to another live thread still runs its Python handler on the main thread, so a storm can cut the entry
after `SIG_BLOCK`, then cut `_given_back` on its first line or inside its `SETMASK`. `restore5.py 20000 0` with an
idle daemon thread: the mask stayed blocked in 38 of 80000 blocks; with no second thread, 0 of 20000. A blocked
mask outlives the teardown: once the other threads exit, Ctrl-C is never delivered.

## Decomposition

surfaces: `_teardown_signals` and `_given_back` in `tools/jobserver/shutdown.py`
guards: a continuous SIGINT storm from another process with a live daemon thread leaves the caller's mask as it was
gap: any Python-level mask-back has a bytecode window an async exception can cut; the row narrows it, it cannot close it
track: judgement — where the remaining window may sit, and whether to keep masking at all

## Decision

The architect's, round 202, 2026-12-05, on main 973fd4d6 (Python 3.13; prototype /tmp/claude-0/arch-1649/proto).

```text
Route:     `_swapped_in` blocks and swaps inside `try:` and gives the mask back in `finally:` with the C call
           `_signal.pthread_sigmask(SIG_SETMASK, before)` - no eval-breaker check between a raise and the unblock;
           the body never runs masked, so `_given_back` stops touching the mask. `_signals_held` (_io.py) gets the
           same shape. Measured: C call 0 of 100000 blocked, the `signal.` wrapper 27; main r6.py 158 of 20000,
           prototype 0 in four runs.
Rejected:  retry the mask-back in `_given_back` (69 of the 158 were raised before it ran, in contextlib); masking the
           pool's threads (callers' threads still take it; children inherit); dropping the mask.
Files:     tools/jobserver/shutdown.py, tools/jobserver/_io.py, tests/checkpoint_walk.py (new injector: sys.monitoring
           PY_START/C_RETURN/backward JUMP), tests/unit/test_an_interrupt_at_any_check_point_leaves_the_teardowns_mask_and_handlers.py;
           retire two tests in test_a_second_interrupt_during_teardown_leaks_no_worker_or_fd.py the walk covers.
Guard:     the walk raises through the installed handler at every check point in `_teardown_signals` and
           `_signals_held`, exhaustive plus 20 seeds of 2-4 hits, main-thread and second-thread modes: the mask ends
           the caller's. Acceptance: `restore5.py 20000 0`, four runs, 0 blocked.
Mutation:  SIG_BLOCK back above `try:`; `signal.pthread_sigmask` in the finally. Each red.
Class:     product
Invariant: the thread's mask is owned once per teardown and ends equal to the caller's.
Split:     one track with UX-1700 and UX-1701; this commit first, it builds the injector.
```

## Required Fix

Give the mask back in the entry's own `finally` right after the swap, and retry the mask-back in `_given_back` the
way `_completed` retries a close; measure what window remains and name it in the Outcome.

## Out of Scope

The forwarding chain's growth over repeated cut teardowns (depth 25 after 6000 storm blocks, `chain.py`); a
`RecursionError` seen once in a 20000-block run, not separated from the probe.

## Acceptance Test

`restore5.py 20000 0`, four runs: 0 blocked masks. Mutation: drop the retry (red).

## Outcome (round 202, 2026-12-05) — 🟢 Done

**Premise:** held — a Python-level mask-back a raise can cut leaves the mask blocked; 11 and 7 of 20000 on main.

### The gap, measured

```text
$ R=/mnt/project-files/round-202-breaker/teardown      # README.txt there; ROOT is the tree under test
$ python3 -I $R/restore5.py <main 973fd4d6> 20000 0    # 2 runs: a daemon thread alive, SIGINT in a tight loop
{'ki': 145, ..., 'mask_left_blocked': 11, "MASK@[... ('contextlib.py', 141, '__enter__'), ('shutdown.py', 87, '_teardown_signals'), ...]": ...}
{'ki': 291, ..., 'mask_left_blocked': 7, ...}
$ python3 -m pytest -q tests/unit/test_an_interrupt_at_any_check_point_leaves_the_teardowns_mask_and_handlers.py   # on main's shutdown.py, _io.py
E   AssertionError: 20 runs: ["thread storm from 50: mask ['SIGHUP', 'SIGINT', 'SIGTERM', 'SIGUSR1']", ...
E   AssertionError: 145 runs: ["thread one at 12: mask ['SIGHUP', 'SIGINT', 'SIGTERM', 'SIGUSR1']", ...
8 failed in 1.75s          (20, 145, 46, 56, 28, 169, 53, 73 runs per case)
```

`_signals_held` lost the mask to one signal at the end of its own `signal.pthread_sigmask(SIG_BLOCK)` wrapper
(point 12, before `before` is bound); `_teardown_signals` to a storm that cut each swap try and `_given_back`.

### After

```text
$ python3 -I $R/restore5.py <this commit> 20000 0      # four runs
ki 73, 121, 172, 90          mask_left_blocked 0, 0, 0, 0
$ python3 -m pytest -q tests/unit/test_an_interrupt_at_any_check_point_leaves_the_teardowns_mask_and_handlers.py
3.12.3: 8 passed in 1.18s    3.13.18: 8 passed in 1.50s    3.14.6: 8 passed in 0.75s
```

Both swaps block inside `try:` and give the mask back in `finally:` with `_signal.pthread_sigmask`, whose only
check point is after its unblock; `_given_back` no longer touches the mask. `tests/checkpoint_walk.py` lands a
signal at every check point - PY_START, PY_RESUME, C_RETURN (which `CALL` turns on: 53 of the teardown's 111
points on 3.13, `kinds2.py`), backward JUMP: one there, a storm from there, 20 seeds of 2-4, main-thread (`pthread_kill`, the
mask defers it) and second-thread (the handler runs whatever the mask). A raise in a JUMP callback skips the
enclosing `finally` and `except` on 3.12 and 3.14 (`python3 -I $R/jumpbug.py`: 3.12.3 and 3.14.6 `[0, 'caught']`,
3.13.18 `[0, 'finally', 'caught']`); the walk probes that at import and there carries a jump's landing to the
next point. With a version gate (`>= (3, 13)`) instead, 3.14.6 read 6 failed, 2 passed. The remaining window,
named: contextlib's `__enter__` after the generator yields with every swap try cut - the generator is dropped and
its close restores.

### Mutations verified red and reverted (5)

| # | mutation | reddened (3.12, 3.13 and 3.14) |
|---|---|---|
| M1 | `_swapped_in`: `SIG_BLOCK` back above `try:` | 4 of 8 (teardown cases) |
| M2 | `_swapped_in`: `signal.pthread_sigmask` in the `finally` | 4 of 8 |
| M3 | `_signals_held`: `SIG_BLOCK` above `try:` | 4 of 8 (signals_held cases) |
| M4 | `_signals_held`: `signal.pthread_sigmask` in the entry's `finally` | 4 of 8 |
| M5 | `_swapped_in`'s `finally` gives back `SIG_UNBLOCK _DEFERRED`, not the caller's mask | 2 of 8 (mask_usr1_int) |

Retired from `test_a_second_interrupt_during_teardown_leaks_no_worker_or_fd.py`, each on its own mutation, read on
main: `test_the_teardown_gives_a_callers_own_mask_back` reddens on main only under `SIG_UNBLOCK` for the
caller's mask (here M5: it and the walk both red). `test_an_entry_cut_after_its_mask_still_gives_the_mask_back`
reddens on main only with the entry's retry and `_given_back`'s mask-back both gone (each alone: green), the
mask left by a cut entry; here that is M1 (it and the walk red); on this commit it patches a call the swap no
longer makes and fails regardless.

### Deviation from the Required Fix

The Decision's route: the C call in the entry's `finally`, no retry in `_given_back` (69 of the architect's 158
were cut before it ran); the Acceptance's "drop the retry" mutation is M1/M2.

```text
$ python3 -m pytest -n 2 -q <56 files naming shutdown or _io, + test_every_skip_reason_is_declared.py>
1 failed, 854 passed in 135.16s   (test_replaying_identical_lines_is_linear: timing; alone 1 passed in 5.44s)
```

### Review: the walk kept its dropped guards for a later test (#397, `945794437`, 3.12)

`run` returned the region's exception with its traceback, whose frames held each `_teardown_signals` it dropped at
`yield`, so the gen-0 collect missed them; a full collect on a pool thread closed them mid-test and replayed a
pending signal into the live step. CI `test (3.12)` and `bst-tests`: 582 unraisables in
`[admission-after-raise]`, and its extra `pool-stop` row. Fix: `run` drops the traceback.

| `/usr/bin/python3.12 force.py walk thread` (walk, then a thread's `gc.collect()` in the pool stop) | errors |
|---|---|
| before | `admission-stop`, `pool-stop` (3 of 3) |
| after | `admission-stop` (3 of 3); suspended guards after a walk 80/94 -> 0 |

Guard `test_a_walk_leaves_no_guard_for_a_later_collection_to_close`: `raised = exc` -> 4 failed, 20 passed; reverted 24 passed.

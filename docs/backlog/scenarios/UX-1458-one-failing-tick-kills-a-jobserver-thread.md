# UX-1458: one failing tick kills a jobserver thread for the rest of the capture

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-1455 | **Blocks:** — | **Found by:** the jobserver scenario doc, round two, 2026-12-01 | **Serves:** every `--jobserver` and `--plan` capture | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_jobserver_thread_outlives_a_failing_tick.py`

## Motivation

The four `_run` loops in `tools/jobserver/pool.py` (`PoolController`'s
pool and audit, `Broker`, `AdmissionBroker`) had no exception boundary:
one raise ended the daemon thread silently and the pool stopped moving
for the rest of the build (UX-1455 was one such raise). Every ledger
append was a bare `open(..., "a")`, so a full disk raised out of the
tick too, mid-grant:

```text
$ python3 -m pytest -q tests/unit/test_a_jobserver_thread_outlives_a_failing_tick.py   # base pool.py
11 failed, 9 warnings in 1.97s
```

Each loop died on one scripted raise and on `ENOSPC`; under `ENOSPC`
`Broker.tick` raised after its grant and before handing the remainder
back to the vault, and `AdmissionBroker.tick` raised before dropping
the granted request from its pending list.

## Decomposition

Input classes: a step that raises once; a step that raises while the
ledger is full, so the `error` row cannot land either; a tick that
completes with every ledger append refused. Loops: pool, audit,
broker, admission.

## Required Fix

In `tools/jobserver/pool.py`: one `_run_guarded` loop the four `_run`
methods share, writing `{"event":"error","loop":...,"error":...}` and
waiting out the interval; one `_append_row` for every ledger write,
which returns `False` on `OSError` instead of raising. The rows are
bounded: the text is cut at `_ERROR_TEXT_MAX` (200), and the error last
written, raised again, is counted and written once as `repeats` when a
different error comes or the loop stops.

## Out of Scope

Malformed request or decision rows (`[]` raises `AttributeError` in
`_scan_requests`/`_scan_decisions`) are caught here, not parsed away.

## Acceptance Test

`test_a_jobserver_thread_outlives_a_failing_tick.py`: each loop alive
after a raise, with exactly one `error` row naming it; each alive under
`ENOSPC`; a full disk loses no tick, no broker token and grants no
admission twice; one interval wait per step, counted through a scripted
stop event; 50 identical errors are 2 rows. Mutation: `_run_guarded`
without its `try` reddens the eight survival tests.

## Outcome

## Outcome (round 180, 2026-12-01) — 🟢 Done

**Premise:** held — every loop died on one raise and on a full disk.

### The gap, measured

```text
$ cp <980a560d's pool.py> tools/jobserver/pool.py
$ python3 -m pytest -q tests/unit/test_a_jobserver_thread_outlives_a_failing_tick.py
15 failed, 1 passed, 9 warnings in 2.01s
```

The 9 warnings are pytest's unhandled-thread-exception reports, one per
dead thread; the pass is the pacing control. On this row's first fix
the verifier's holes held: 3 failed (no repeat count, no cap), and an
hour of one failing pool tick wrote a row each tick:

```text
$ python3 errhour.py <scratch>    # 14,400 ticks, the same OSError, 300-byte message
14400 rows, 5,986,598 bytes       # first fix
2 rows, 547 bytes                 # after
```

### After

```text
$ python3 -m pytest -q tests/unit/test_a_jobserver_thread_outlives_a_failing_tick.py
16 passed in 1.88s
```

### Mutations verified red and reverted (10)

| # | mutation | reddened |
|---|---|---|
| B1 | `_run_guarded` calls `step()` outside its `try` | 12 of 16 |
| B2 | `_append_row` re-raises `OSError` | 7: every `ENOSPC` test |
| B3 | no `error` row written | 7: the four loops and the three row tests |
| B4 | `PoolController._run` back to its bare loop | 3: the pool loop, `ENOSPC`, its pacing |
| B5 | `Broker._log` back to a bare `open` | 1: the full-disk broker token |
| B6 | `owner._stop.wait(interval_s)` replaced by `pass` | 2: the pacing count, passing and failing |
| B7 | every repeat written | 2: the repeat and change tests |
| B8 | no `repeats` row at stop | 1 |
| B9 | no `repeats` row when the error changes | 1 |
| B10 | no cap on the text | 1 |

Every B run reverted to 16 passed. B5 leaves the broker thread alive
(the boundary catches it), and that test stays green: the tokens are
what it loses.

### Deviation from the Required Fix

The row's literal reading wrote one `error` row per failing tick; the
verifier asked for bounded rows. A success between two identical
errors does not restart the count, so a flapping error is bounded too.

### Review (2026-12-01)

Gap: `_controller` left capacity at `os.cpu_count()`, so on a host of 9 or
more CPUs `busy_cores=9.0` was not over capacity (`('hold', 3)`, not
`('withdraw', 1)`). The full-disk pool test now forces `cpu_count` to 16
and `_controller` passes `capacity=4`.

```text
$ python3 -m pytest -q tests/unit/test_a_jobserver_thread_outlives_a_failing_tick.py
base + cpu_count 16:  1 failed, 15 passed       # test_a_full_disk_loses_no_pool_tick
fixed:                16 passed
mutation capacity=16: 1 failed, 15 passed       # reverted, 16 passed
```

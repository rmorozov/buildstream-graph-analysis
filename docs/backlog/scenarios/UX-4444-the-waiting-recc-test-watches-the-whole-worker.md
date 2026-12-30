# UX-4444: the test of a hung cache server waits on what else its worker does

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the daily timing run 52746131182 on `fbc4fb65e`, 2026-12-30: the file took 20.2 s against 1.1 s recorded | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** bounded | **Reading:** container

**Flake:** `tests/unit/test_a_capture_names_the_cache_it_waits_for.py`

**Guard:** `tests/unit/test_a_capture_names_the_cache_it_waits_for.py`

## Motivation

`test_a_real_recc_that_waits_is_told_on_stderr` gives the watch the test worker as the build. Two things of the worker delay the warning, up to the test's limit of 20 s:

- A look that costs CPU spaces the next one out by 50 times its cost (`SHARE`). A full garbage collection of the worker's objects can fall into a look: 0.39 s here with the tests only collected, so 19 s.
- Every other child of the worker counts as the build. One that uses a core says the build is not waiting.

```text
$ cat > /tmp/heap.py <<'PY'
import gc, sys, time
def pytest_collection_finish(session):
    gc.collect(); began = time.thread_time(); gc.collect()
    print(len(session.items), "tests, one collection", round(time.thread_time() - began, 2), "s", file=sys.__stderr__)
PY
PYTHONPATH=/tmp python3 -m pytest tests -q --collect-only -p no:xdist -p heap 2>&1 >/dev/null | tail -1
31519 tests, one collection 0.39 s
```

Which of the two it was on the runner is not known: the job keeps no seconds for each test. The collection fits better, as it alone gives one long wait and then a pass.

## Decomposition

surfaces: the test's own cell
inputs: a full collection in a look; a busy child of the worker
track: bounded

## Required Fix

The time the test takes does not depend on the worker's heap or its other children.

## Out of Scope

`tools/cache_watch.py`: in a capture the build is all it has under it, and its heap is small.

## Acceptance Test

With each of the two planted, the test takes as long as alone.

## Outcome (round 359, 2026-12-30) — 🟢 Done

The watch sees the worker and the test's own recc, both still read from `/proc`, and a look costs the next one no more than itself. The test runs alone, beside a busy child, and with 0.45 s of CPU spent in the first look:

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_a_capture_names_the_cache_it_waits_for.py -k real_recc --durations=3
0.96s call  ..stderr[a collection in a look]
0.51s call  ..stderr[alone]
0.51s call  ..stderr[a busy child]
3 passed, 49 deselected in 2.62s
```

The same command with each part of the fix taken out:

| mutation | reddened |
|---|---|
| `SHARE` left at 50 | `a collection in a look`, after 20.05 s |
| the worker's other children seen | `a busy child`, after 20.02 s |

**Deviation from the Required Fix:** none.

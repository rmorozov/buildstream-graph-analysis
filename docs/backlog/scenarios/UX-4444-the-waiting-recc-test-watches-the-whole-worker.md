# UX-4444: the test of a hung cache server waits on what else its worker does

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the daily timing run 52746131182 on `fbc4fb65e`, 2026-12-30: the file took 20.2 s against 1.1 s recorded | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** bounded | **Reading:** container

**Flake:** `tests/unit/test_a_capture_names_the_cache_it_waits_for.py`

**Guard:** `tests/unit/test_a_capture_names_the_cache_it_waits_for.py`

## Motivation

`test_a_real_recc_that_waits_is_told_on_stderr` gives the watch the test worker as the build. Two things of the worker delay the warning, up to the test's limit of 20 s:

- A look that costs CPU spaces the next one out by 50 times its cost (`SHARE`). A full garbage collection of the worker's objects can fall into a look: 0.34 s here with the 31,513 tests only collected, so 17 s.
- Every other child of the worker counts as the build. One that uses a core says the build is not waiting.

```text
planted beside the test                     the test took
nothing                                            0.5 s
a child that uses a core for 8 s                   8.4 s
a full collection, 2 million lists                 8.9 s
a full collection, 4 million lists                15.9 s
a full collection, 9 million lists                20.7 s, failed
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

The watch sees the worker and the test's own recc, both still read from `/proc`, and a look costs the next one no more than itself.

```text
planted                                     before           after
a child that uses a core for 8 s             8.4 s           0.5 s
a full collection, 4 million lists          15.9 s, passed   passed, the whole run 2.9 s
a full collection, 9 million lists          20.7 s, failed   passed, the whole run 5.8 s
```

| mutation, with its plant beside the test | the test took |
|---|---|
| the next look is spaced by 50 times the cost again; 4 million lists | 16.0 s |
| the worker's other children are seen again; the busy child | 8.5 s |

The plants are not in the tree: without one, either mutation passes.

**Deviation from the Required Fix:** none.

# UX-4260: a compile that is first seen in the moment of its exec never warns of a hung cache server

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the daily timing run, red on `889c09d18`, 2026-12-29 | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_capture_names_the_cache_it_waits_for.py`

**Raises:** `tools/cache_watch.py`

## Motivation

`test_a_real_recc_that_waits_is_told_on_stderr` was red. `tools/cache_watch.py` reads the environment of each recc once and keeps the answer. In its exec a process has its new name before its environment, so the file reads empty,
the recc is judged as one that may be on a farm, and the warning that a cache server hangs never comes. A tight poll met that moment in 1,237 of 2,000 starts, and all 1,237 read right 2 ms later. How often a build meets it is not measured.

## Decomposition

surfaces: `tools/cache_watch.py` (`_cache_only`, `_another_config`, `Looks`)
inputs: `environ` and `cmdline`, each empty or not readable at the first look; a recc, a casd and a bst
track: bounded

## Required Fix

Nothing is concluded from a file that reads empty; the next look asks again.

## Out of Scope

What a look costs, and the 5 s after which it warns.

## Acceptance Test

With the first read of each file empty, the build that waits is told (container). Mutation: each empty answer kept.

## Outcome

```text
$ python3 -m pytest -q tests/unit/test_a_capture_names_the_cache_it_waits_for.py
50 passed in 1.11s
```

An answer is kept only where something was read, so the next look, a second later, asks again. The same moment had two more ways to silence the warning, both fixed: a casd whose `cmdline` read empty was taken for one that serves another cache,
and a bst whose `environ` read empty for one with another configuration, which was never taken back.

```text
the first read of each recc's environ forced empty, the real recc's test
before   1 failed    AssertionError: '1 compile waited' in ''
after    1 passed
500 starts polled in their exec, after the fix: 365 read empty at first, and all 365 read right when asked again
```

| mutation | reddened |
|---|---|
| an empty `environ` is an answer | 2 cells |
| an empty `cmdline` is an answer | 2 cells |
| a bst with no `environ` yet is on another configuration | 1 cell |
| asked at every look | the count of reads |

**Not covered:** a recc whose environment another user owns is asked at every look and never judged; before, it was judged once as one that may be on a farm. Neither warns.

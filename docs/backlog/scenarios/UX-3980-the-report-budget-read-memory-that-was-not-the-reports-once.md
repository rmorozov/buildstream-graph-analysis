# UX-3980: the report's memory budget was read 854 bytes a process too high, once

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** CI on PR 574 (`f20ab44fd` merged with `00b87dc88`, job 160875547896), 2026-12-27 | **Serves:** R4 | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Flake:** `tests/unit/test_the_report_fits_a_budget_per_process.py`

**Guard:** none — open, no guard named yet

## Motivation

One run of `suite (1)`, Python 3.12, four xdist workers. Alone is `costs` of the same file in a plain interpreter, 3.13:

```text
bytes a process     CI, red    alone    budget
worker                1,954    1,100     1,130
worker's store        1,101      247       275
parent                  210      210       255
opens                    30       30        35
```

The worker's peak and what it still holds after its parse are higher by the same 854, about 3.8 MB over the 4,500 processes, and the two other parts by nothing.
So 3.8 MB came in while the large log was parsed, and stayed until the fold ended. The report's code was the same in each green run: 5 of 5 here, 2 of 2 of another machine on each
of main, PR 573 and this head.

`tracemalloc` counts every thread of the interpreter. A thread that keeps 600 bytes each 0.5 ms raised the same two parts by about 40 bytes each and `parent` by 0.5: the shape of the red, not its size.
**Which thread, or what else, is not known.** The 46 files of that shard up to this one leave up to 82 threads in a worker, all parked; none allocated in 1.5 s after any file.

## Decomposition

surfaces: `tests/unit/test_the_report_fits_a_budget_per_process.py`
inputs: the measurement alone; beside a thread that allocates
track: judgement

## Required Fix

The cause of a second red is named from what the test prints: at a budget passed, the largest allocations of the measurement by file and line, and the threads alive. Where they are not the
report's, the slopes are read in an interpreter of their own.

## Out of Scope

The budgets themselves: none is raised (`UX-3782`).

## Acceptance Test

With a planted thread that allocates during the measurement, the red names its line. With a planted cost in the fold, the budget is still red.

# UX-4443: the interpreter's own table of names can double inside the report's memory budget

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the daily timing run 52746131182, red on `fbc4fb65e`, 2026-12-30 | **Serves:** R4 | **Topic:** guards | **Area:** tests | **Shape:** bounded | **Reading:** container

**Flake:** `tests/unit/test_the_report_fits_a_budget_per_process.py`

**Guard:** `tests/unit/test_the_report_fits_a_budget_per_process.py`

## Motivation

`test_a_cost_in_the_fold_is_over_its_budget_alone_as_well` read -1,864 bytes a process where more than 275 was expected. It is the second red of this file, and `UX-3980` left the first one's cause unknown.

The parse interns each element's and sandbox's name (`sys.intern`, `bst_native_build_tracer.py:5854`). Python keeps every interned string of the process in one table. The table doubles when it is full, whoever adds the last name; in a test worker the other tests have filled it. One doubling is 3,844,784 bytes, and both reds are that number:

```text
                              read     without it   the difference x processes
UX-3980's, in the large log   1,954         1,100       854 x 4,500 = 3,843,000
this one, in the small log   -1,864           806     2,670 x 1,440 = 3,844,800
```

## Decomposition

surfaces: `costs` in `tests/unit/test_the_report_fits_a_budget_per_process.py`
inputs: the table a few names short of doubling as the small log, or the large one, is read
track: bounded

## Required Fix

What the interpreter's table takes is not read as the report's.

## Out of Scope

The budgets, and the report's own interning: it is what keeps a name once.

## Acceptance Test

With the table brought to six names short of doubling, the slopes are those of a new interpreter. Mutation: the names not interned first.

## Outcome (round 359, 2026-12-30) — 🟢 Done

**Premise:** held, and it names `UX-3980`'s cause as well.

The names a log holds are interned before its measurement and kept until its end, so the measured parse adds none. The table was filled by hand, 87,375 names after a doubling, as one log begins:

```text
bytes a process, worker's store      before    after    never near a doubling
large log, no planted cost          1,956.2    247.4    247.4
small log, 400 bytes planted       -4,534.2    805.7    805.8
```

The doubling made here is the next one, twice the size of CI's.

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_the_report_fits_a_budget_per_process.py
18 passed in 29.41s
```

| mutation | reddened |
|---|---|
| the names are not interned first | the new test |
| the sandboxes' names left out | the new test |

**Deviation from the Required Fix:** none. **Not covered:** a doubling by a string that another thread interns meanwhile.

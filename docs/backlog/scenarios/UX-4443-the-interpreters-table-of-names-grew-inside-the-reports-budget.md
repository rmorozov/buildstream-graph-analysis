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

The names a log holds are interned before its measurement and kept until its end, so the measured parse adds none. The table filled by hand as the large log begins, on Python 3.13:

```text
$ cat > /tmp/full.py <<'PY'
import pathlib, sys, tempfile, tracemalloc
from tests.unit import test_the_report_fits_a_budget_per_process as t
kept, real, mode = [], t.costs, sys.argv[1]
def fill():  # one doubling, then 87,375 of the 87,381 names that fit before the next
    grew = 0
    tracemalloc.start()
    while grew < 1_900_000 or len(kept) < 10_000:
        kept.append(f"probe-{len(kept)}")
        was = tracemalloc.get_traced_memory()[0]
        sys.intern(kept[-1])
        grew = tracemalloc.get_traced_memory()[0] - was
    tracemalloc.stop()
    kept.extend(sys.intern(f"more-{n}") for n in range(87_375))
def costs(tmp, processes, *rest, **asked):
    if processes == t.LARGE and mode != "new":
        fill()
    return real(tmp, processes, *rest, **asked)
t.costs = costs
if mode == "before":
    t.interned = lambda log: []
slope = t.slopes(pathlib.Path(tempfile.mkdtemp()), False)[0]
print(mode, {part: round(cost, 1) for part, cost in slope.items()})
PY
for mode in new before after; do PYTHONPATH=. python3 /tmp/full.py $mode; done
new {'worker': 1100.1, "worker's store": 247.4, 'parent': 210.1, 'opens': 30.1}
before {'worker': 2808.9, "worker's store": 1956.2, 'parent': 210.2, 'opens': 30.0}
after {'worker': 1100.1, "worker's store": 247.4, 'parent': 210.2, 'opens': 30.4}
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

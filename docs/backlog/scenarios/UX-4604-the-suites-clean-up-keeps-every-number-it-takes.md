# UX-4604: the suite's clean-up keeps every number it takes

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** main's runs of `f14967379` (job 163928894963) and `231ebbac4`, 2026-12-31 | **Serves:** a session reading a red run | **Topic:** guards | **Area:** tests | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_file_that_leaves_descriptors_open_is_named.py`, `tests/unit/test_a_fifo_a_test_leaves_open_is_let_go.py`

## Motivation

The job that runs the suite with BuildStream (32,120 tests on two workers) was red twice in a day, on different tests:

```text
f14967379  15 of test_the_slots_an_element_held_are_named.py: make 4.2.1, 4.3 and 4.4.1 abort,
           "bit out of range 0 - FD_SETSIZE on fd_set" or "buffer overflow detected"
231ebbac4  test_1_the_tee_gives_up_on_a_descendant_that_outlives_bwrap: its stderr file is empty
```

`select` takes no descriptor of 1,024 or more. A worker that holds a thousand opens a test's pool above that, and hands the number to a real make.

## Decomposition

surfaces: `tests/conftest.py`, `tests/descriptors.py`, the test files that leave most open
inputs: a file that leaves pipes, FIFOs of its own, a FIFO a thread still reads; a worker near the limit
gap: `pool_fifos` puts `/dev/null` at a left FIFO's number and never closes it; nothing counts what a test leaves
track: bounded

## Required Fix

A number that `pool_fifos` took is closed once no thread can be parked on it. A test file that leaves many files open is red by its name.

## Out of Scope

The shim's own `select` (`tools/native_trace/bwrap_shim.py`): one Low line in the round document.

## Acceptance Test

The files that open pipes, on four workers, leave each worker far from 1,024. A file that leaves more than ten is red and named. Red on main's fixture.

## Outcome

**The cause, on `231ebbac4`.** The first red's file, with files held open in the test process (`HELD=N`, `docs/audits/data/round-376/open_files.py`):

```text
$ HELD=N python3 -m pytest -p open_files -n0 tests/unit/test_the_slots_an_element_held_are_named.py
0       62 passed
1010    62 passed
1030    15 failed, 47 passed: CI's 15 cells, 10 of "bit out of range", 5 of "buffer overflow"
```

The second red's test is the same: it passes at 0 and reads an empty stderr at 1,030.

**Who leaves them.** Main's whole suite on four workers, stopped at 66%: 1,102 left open, 938 of them `/dev/null` that `pool_fifos` put there and never closed. One worker held 562.

**After.** The 47 files that use the pool's harness or leave the most pipes, on four workers, `FDLOG=DIR` and the same plugin:

```text
         left open per worker      in all    result
main     112, 217, 283, 145        757       1262 passed, 1 skipped, 111 s
now      14, 17, 13, 13            57        1262 passed, 1 skipped, 112 s
```

A worker starts with about 12. The numbers are closed at the end of a file, not of a test, so one file may still hold many while it runs: 241 was the most.
All 212 files that open a pipe or left something in main's run: 7,606 passed; 2 failed, on main too, for a `bwrap` this machine lacks.

**What is closed when.** A number stays `/dev/null` while a thread its test started runs. A `HarnessThread` is not waited for: it steps only when its harness says so.
Pipes are let go in the ten files that ask with `pipes_let_go`; not everywhere, since the browser a worker's tests share is on pipes.
A file may leave ten, as a shared browser or a server does; a worker that holds 512 at the end of any file is red with the five files that left most.

**A real build does not get there.** BuildStream 2.8.2 on a manual element, the caller holding 1,100 inheritable files, a stand-in `bwrap` that reads its own `/proc/self/fd`:

```text
caller holds 0       {"held": 3, "top": 2, "next": 3, "ppid": "buildbox-run"}
caller holds 1100    {"held": 3, "top": 2, "next": 3, "ppid": "buildbox-run"}
```

So the shim opens the pool at 3, and make gets that number.

| # | mutation of `tests/descriptors.py` | reddened |
|---|---|---|
| M1 | the numbers are never closed, as on main | `twelve let go`, `its own FIFOs`, `FIFOs of a harness` |
| M2 | closed under a thread that runs | `FIFOs a thread may read` |
| M3 | a harness thread is waited for | `FIFOs of a harness` |
| M4, M5 | a file may leave 12, or 9 | `twelve`, `ten` |
| M6 | the worker is not judged | `a full worker` |
| M7 | `pipes_let_go` lets nothing go | `twelve let go` |
| M8 | `pool_fifos` lets nothing go | `its own FIFOs`, `FIFOs of a harness` |
| M9 | a number taken again waits for the first test's threads alone | `numbers taken again under a thread` |
| M10 | any `/dev/null` at the number is closed | `a /dev/null of a test's own` |

M9 and M10 are the outside review's finding on `6dd6be2b3`: a later test may close a number and open its own file there. A number now waits for the
threads of every test that left it, and only the `/dev/null` put there by the clean-up is closed.

**Deviation:** the whole suite on two workers with BuildStream was not run here; that job runs on main after the merge.

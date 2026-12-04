# UX-1670: two linear-time guards red under a loaded runner

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the merge steward, PR 372's `test (3.12)` job run 47378419468, twice, 2026-12-04 | **Serves:** R4 | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** runner:test

**Guard:** `tests/unit/test_the_make_scan_is_linear_in_a_words_length_and_the_argument_count.py`, `tests/unit/test_the_escape_reader_folds_finished_subtrees.py`, `tests/unit/test_width_used_reads_drivers_by_name_and_work_beside_them.py`, `tests/unit/test_every_token_write_is_counted.py`

## Motivation

On head b9ada9008 the same job red twice with 15720 passed; the second run's three reds were
`test_32000_arguments_are_read_inside_their_bound[bash-'-j\x0b8']` and `[bash-'-j \t8']` ("bash: past the 8 s
bound") and `test_tools_beside_a_child_that_never_ends_read_in_linear_time` (`{10000: 0.571, 40000: 2.171}`, a ratio
of 3.80 for 4x). PR 374, a superset of that head, ran the same suite green. A wall bound read in a loaded xdist
worker measures the runner, not the scan.

Main's own push run on 39d24fb19 reds the two make-scan cases on 3.11 and 3.14; PR 376's run on 220c1134f reds
them too, with the scan at 1.32 s at merge-base and 1.33 s at head. The same runs red `F_SETPIPE_SZ` with EPERM in
pipe-sizing setups (7 in `test_every_token_write_is_counted`), the user's pipe-page quota, a second load class.

## Required Fix

Read each bound against a baseline timed in the same run (a ratio), or on CPU time, so load moves both sides; size
a test pipe from what the kernel gives once the quota is spent.

## Out of Scope

The scans themselves; the pipe quota itself, which the runner owns.

## Acceptance Test

The make-scan file green with every core spun; the pipe tests green with new pipes at 2 pages and EPERM on any
growth. Mutation: a bound below the scan's CPU (red); the fixed 61,440-byte fill back (red).

## Outcome

The gap: main's push runs on 39d24fb19, b786d8ebc and 9f647d150 red 1-3 `test` cells each on these three classes;
PR 376 on b9cd4d082 red 7, all `F_SETPIPE_SZ` EPERM in `test_every_token_write_is_counted.py`.

The close: `_timed` holds the scan's `RUSAGE_CHILDREN` CPU to the bound, with 8x the bound as a wall hang guard; the
escape reader and the 600-deep recursion (0.105 s of wall on push run 47391667092, 3.13) read `process_time`; `jobserver_harness.pipe_room` returns 16 pages or, on EPERM, `F_GETPIPE_SZ`, and
each fill leaves one free page of that. With 4 of 4 cores spun by `sh` loops: `pytest -k 32000` 6 passed, 17.9 s.
`eperm2.py` (/mnt/project-files/steward-breaker-2026-12-04/) (new pipes at 8,192 bytes, EPERM on growth) over the two pipe files: 40 passed; on the
tree before, 7 failed.

| Mutation | Guard | Result |
|---|---|---|
| `bound={"dash": 0.01, "bash": 0.01}` | `-k 32000` | 6 failed |
| `took < 1 * max(small, 0.05)` | `-k 32000` | 6 failed |
| `elapsed < 0.0001` on the 600-deep recursion | `-k 600` | 1 failed |
| the fixed `F_SETPIPE_SZ 65536` + 61,440-byte fill, under `eperm2.py` | the two pipe files | 7 failed |

Deviation: PR 378's `bst-tests (ubuntu-24.04)` read 2.42 s of CPU for the 40,000 tools (4.2x the 10,000), so the
escape reader's absolute bound is 10 s of CPU; the 8x ratio is the linearity guard. PR 378's `test (3.12)` then read bash's 32,000
arguments at 9.93 s of CPU against 8 (4.06 s here), so that bound is 8x the same scan's 8,000 arguments, timed in
the same test (here 3.4-4.9x; quadratic 16x), with 40 s of CPU as the ceiling.


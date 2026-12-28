# UX-3826: the short spinners' wait was held against the scheduler's share

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** main's CI on 7592a7e47, 2026-12-26 | **Serves:** R4 | **Topic:** guards | **Area:** tools/native_trace | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_process_wall_splits_into_run_queue_and_blocked.py`

## Motivation

`bst-tests (ubuntu-24.04)` on 7592a7e47 (job 160620412749), 1 of 28,966: a hundred spinners of 6 ms beside four neighbours on two CPUs waited 337 ms
in all and ran 359 ms, and the test asks for more wait than run. How a wall divides between the two is the scheduler's and the host's; the hook's
claim is that the two fill it. The wait was 0.94 of the run there; here 2.13 to 2.68 quiet and 2.79 to 4.01 beside eight burners, 8 runs each.

## Decomposition

surfaces: `tests/unit/test_a_process_wall_splits_into_run_queue_and_blocked.py`
inputs: neighbours, no neighbours
track: mechanical

## Required Fix

Hold what the hook says and not what the scheduler did: a spinner never blocks, so its run and its wait fill its window.

## Out of Scope

Why that runner's probes waited so little.

## Acceptance Test

With no neighbours, where the wait is about a third of the run, the cell is green; a hook that reports half the wait or half the run reddens it.

## Outcome (round 328, 2026-12-26)

**Premise:** held. The cell now asks that run and wait together leave at most a tenth of the window, and that the wait is at least a tenth of it.
Three tries, as the file's other cells of this kind have: what a hypervisor steals is in neither.

```text
                              wait / run      of the window in neither (8 runs each)
four neighbours, quiet        2.13 to 2.68    0.0005 to 0.0063
four neighbours, 8 burners    2.79 to 4.01    0.0003 to 0.0016
no neighbours, quiet          0.18 to 0.31    0.0006 to 0.0110        main's test is red here, this one green
```

| # | mutation of `format_sched` | main's test | this test |
|---|---|---|---|
| M1 | half the wait | green | red |
| M2 | half the run | green | red |
| M3 | no wait | not run | red |
| M4 | run and wait exchanged | not run | `test_a_spinner_beside_four_waits_near_half_its_wall` red |

Each line is one edit, one run and one revert; "main's test" is the file at `b5cf94805`:

```text
$ python -m pytest -q -n0 tests/unit/test_a_process_wall_splits_into_run_queue_and_blocked.py -k hundred_short

no neighbours: in `_four_spinners`, `for _ in range(4)` -> `for _ in range(0)`
  main's test   1 failed, 51 deselected in 1.58s    assert 195899005 > 531378885   (wait > run)
  this test     1 passed, 51 deselected in 1.56s

half the wait: in `format_sched`, `now.runq - g_began.runq, now.at` -> `(now.runq - g_began.runq) / 2, now.at`
  main's test   1 passed, 51 deselected in 2.65s
  this test     1 failed, 51 deselected in 5.34s    (run, runq, span, life) [(234668051, 374868936, 985086624, 1368260961), ...]

half the run: `now.run - g_began.run, now.runq` -> `(now.run - g_began.run) / 2, now.runq`
  main's test   1 passed, 51 deselected in 2.65s
  this test     1 failed, 51 deselected in 5.34s    (run, runq, span, life) [(114202328, 727381403, 956200619, 1242644883), ...]
```

**Left:** what made that runner's probes wait so little is not known.

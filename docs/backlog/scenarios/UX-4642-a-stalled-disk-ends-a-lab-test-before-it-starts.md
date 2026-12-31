# UX-4642: a stalled disk ends a lab test before it starts

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** CI on PR 626 (job 163977017508) and PR 628 (jobs 164052947735, 164058649762), 2026-12-31 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_nothing_the_lab_starts_outlives_it.py`, `tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py`

**Raises:** `tools/vcpu/lab.py`

## Motivation

Three lab tests were red in a day:

```text
PR 628  test_a_signal_to_the_lab_mid_run_...    the build never started; "the meter's control socket ...: timed out"
PR 628  test_a_stalled_run_names_what_outliv...  the build never started, the same message, on the second try
PR 626  test_a_capture_planting_300_orphans_... assert (0 == (300 + (2 * False)))
```

The meter rewrites its small files ten times a second in the loop that answers its socket. While the disk holds a write, it answers nothing.

## Decomposition

surfaces: `tests/descriptors.py`, the two test files, `tools/vcpu/lab.py` `_state`
inputs: a stalled disk; a mark the meter did not answer; a host with no `/dev/shm`
gap: the files lie on the runner's disk; the orphan cell judges a run that was refused
track: bounded

## Required Fix

These tests' files are in memory. The orphan cell makes a run again whose mark was refused. A refusal names what the kernel holds the meter on (`UX-3727`).

## Out of Scope

A real lab run on a stalled disk: it is refused, and should be, since its times are no measurement. The 5 s wait.

## Acceptance Test

The lab's two test files pass with pytest's directory on a disk that stops for 8 s at a time.

## Outcome (round 378, 2026-12-31)

**Premise:** held, by reproduction. An ext4 inside another, the outer one frozen 8 s in every 9:

```text
$ stalled_disk.sh DIR 8 1 python3 -m pytest -n0 (the two files) -k "300_orph or signal_to_the_lab_mid"
before   2 failed, 1 passed, twice    "the meter's control socket ...: timed out"  and
                                      "mark: the meter gave no answer in 5 s; state D, 0.07 s of CPU, then state D, 0.07 s of CPU"
after    4 passed, twice; the two files whole, on four workers: 148 passed
```

The kernel's stack of the meter, 183 of 184 samples: `folio_wait_bit < folio_wait_writeback < truncate_inode_partial_folio`. It replaces a file whose old copy
is still being written, and waits for that. The script is `docs/audits/data/round-378/stalled_disk.sh`.

CI's log of the 300 orphans does not say why its run started nothing, so for that red the cause is by reproduction alone.

| # | mutation | reddened |
|---|---|---|
| M1 | the orphan cell asks a refused run for its orphans | `...300_orphans...[mark]` |
| M2 | `_state` never asks what holds the meter | `test_a_meter_the_kernel_holds_says_on_what` |
| M3 | a hidden wait is printed as `0` | the same, `0` |
| M4 | the tests' files are on the disk again | `test_the_labs_files_are_on_no_disk` |

`tools/vcpu/lab.py` grows by 11 lines, the reader of the wait.

**Not the shares:** the job's two reds came after new records gave the six shares other files. `UX-4640` moved none: a share is planned by seconds, not by tier.

**Deviation:** the link test also left an empty directory beside pytest's; it is inside the test's own now.

# UX-3727: the lab's meter is stuck in the kernel for every attempt of a test on CI, and nothing says on what

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** CI on PR 554 (suite 2, jobs 160540449768 and 160546344775), 2026-12-26 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py`

## Motivation

`test_a_refused_run_prints_no_costs_and_a_passing_one_does` failed after three refused attempts, 1 of 8,873 in that shard:

```text
mark: the meter gave no answer in 5 s; state D, 0.10 s of CPU, then state D, 0.12 s of CPU
mark: the meter gave no answer in 5 s; state D, 0.12 s of CPU, then state D, 0.16 s of CPU
```

The re-run failed at the same place in the shard with a silent meter in another test (`UX-3726`). State D is a wait inside the kernel. Whether it is
the disk or the kernel's cgroup code beside tests that fork a lot is not known: `UX-3669` records the state and not the wait. PR 553 ran the
same file in the same shard, with nearly the same neighbours, and passed.

## Decomposition

surfaces: `tools/vcpu/lab.py` `_state`; the meter's loop in `tools/vcpu/accountant.py`
inputs: a meter in state D, S, R or T; a kernel that hides `/proc/PID/wchan` or `stack`
gap: a wait with no name
track: judgement — the record first, then the cause

## Required Fix

The refusal names what the meter waits on, from `/proc/PID/wchan` or `stack` where they can be read. The cause is fixed once a sighting names it.

## Out of Scope

A longer wait than 5 s, and more attempts in `judged`.

## Acceptance Test

A refused run's message carries the wait's name, or says that the kernel hides it (container); the next sighting on CI names the cause.

## Outcome (round 378, 2026-12-31)

**Premise:** held, and the cause is the disk. On a disk that stops for 8 s at a time the lab gives this row's line, `state D` twice with 0.07 s of CPU, and the
kernel's stack says that the meter waits for a file's writeback (`UX-4642` has the readings and the fix for the tests).

A refusal now reads `state D in folio_wait_bit, 0.07 s of CPU`, or `state D in a wait the kernel hides`.

| # | mutation | reddened |
|---|---|---|
| M1 | the wait is not asked for | `test_a_meter_the_kernel_holds_says_on_what` |
| M2 | a hidden wait is printed as `0` | the same |

**Deviation:** the name is read by one more line of the lab, not on CI yet: no run has been refused since.

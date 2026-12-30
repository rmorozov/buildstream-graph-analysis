# UX-4302: a busy host reds the test of the lines a wrapper says within its second

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 352's pull request on `71eb6b098`, job 163051025138 (Python 3.11, beside load), 2026-12-30 | **Serves:** a session reading a red pull request | **Topic:** guards | **Area:** tests | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_line_of_a_wrapper_waits_a_second_at_most.py`

**Flake:** `tests/unit/test_a_line_of_a_wrapper_waits_a_second_at_most.py`

## Motivation

A wrapper gives a line up after a second, and is silent from then on (`UX-3960`). The test that eight lines arrive on a stderr with room never asks whether a line had to wait that long. On the runner, beside load, two came:

```text
At index 2 diff: 'bga: t: line\nbga: t: line\n' != 'bga: t: line\n' * 8
```

The same class as `UX-4281`, in the same file.

## Decomposition

surfaces: the test file, where stderr has room
inputs: a host that stalls a writer over a second; a wrapper that loses a line at once
track: bounded

## Required Fix

A run that took the second is no reading and is made again; a line lost in less still reds the test.

## Out of Scope

`_common.sh`: a line given up on a stalled host is its design.

## Acceptance Test

With each writer of the first run 1.3 s late the old test fails and the new one passes. Mutation: the wrapper is silent after its first line (red).

## Outcome (round 352, 2026-12-30)

`_heard` runs a wrapper again, five times at most, while the run took 0.9 s or more; the last run is judged whatever it took.

```text
$ python3 -m pytest -q tests/unit/test_a_line_of_a_wrapper_waits_a_second_at_most.py
52 passed in 58.54s
every writer of the first run 1.3 s late, the old test    3 failed, 2 passed
every writer of the first run 1.3 s late, the new test    5 passed
```

**Mutation:** `bga_mute=1` after a line that was written: 3 failed.

**Not covered:** that the runner stalled is read from the result, not seen.

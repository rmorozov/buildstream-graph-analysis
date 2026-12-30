# UX-4281: a busy host reds the test of a signal within a wrapper's second

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 351's pull request on `c79cf3fc2`, job 162922089372 (Python 3.12), 2026-12-30 | **Serves:** a session reading a red pull request | **Topic:** guards | **Area:** tests | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_line_of_a_wrapper_waits_a_second_at_most.py`

**Flake:** `tests/unit/test_a_line_of_a_wrapper_waits_a_second_at_most.py`

## Motivation

`test_a_signal_within_the_second_ends_the_wrapper_and_leaves_no_process` (`UX-3960`) starts a wrapper whose line waits a second at most, and signals it. On the runner the wrapper ended well instead:

```text
AssertionError: assert (b'ran\n', 0) == (b'', -15)
```

The test never asks whether its signal was sent within the second. Sent later, it gives exactly that:

```text
sent 0.999 s after the start   (b'', -15)
sent 1.009 s after the start   (b'ran\n', 0)
```

## Decomposition

surfaces: the two tests of a signal
inputs: a signal sent in time; one sent late; a wrapper that drops it
track: bounded

## Required Fix

A signal sent after the second is no reading and is sent again to a new wrapper; one sent in time and dropped still reds the test.

## Out of Scope

`_common.sh`: this change of round 351 does not touch it.

## Acceptance Test

With the first signal 1.2 s late the old test fails and the new one passes. Mutation: the wrapper drops the signal (red).

## Outcome (round 351, 2026-12-30)

Both tests time the signal from before the wrapper starts, and take only one sent under 0.9 s after it; five late ones in a row fail and say so.

```text
$ python3 -m pytest -q tests/unit/test_a_line_of_a_wrapper_waits_a_second_at_most.py -k signal
10 passed, 24 deselected in 17.24s
the first signal 1.2 s late, the old test    1 failed, 5 passed
the first signal 1.2 s late, the new test    6 passed
```

**Mutation:** `bga_say` does not send itself the signal that it held: 9 failed.

**Not covered:** the runner's stall is read from the result, not seen; a second cut short by `UX-4282` would give the same. 25 runs beside 24 busy processes in a container of 4 cores sent the signal 0.04 s late at worst.

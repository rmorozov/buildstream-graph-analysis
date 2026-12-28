# UX-4040: a signal that lands just before a capture's wait is heard at the end of it

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** CI on PR 578 (`14cbb4867`, job 161341148183, `new-tests (2)`, Python 3.11, under load), 2026-12-27 | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Flake:** `tests/unit/test_one_owner_takes_every_signal_of_a_capture.py`

**Guard:** none — open, no guard named yet

## Motivation

`test_a_stopped_captures_signal_is_handled_as_it_continues[a show beside]` stops a capture 50 times, and wants each signal handled within 0.1 s of the SIGCONT. Once the first of the 50 took a quarter of a second:

```text
AssertionError: [0.2505209579999814, 0.00024391199997353397, 0.0001391549999993913, 0.005079786999999669, ...]
```

0.25 s is `POLL_S`, the longest sleep of `wait_open` in `tools/bst_run_wrapped.py`. Read from the code and not reproduced: Python's own handler only sets a flag, and the main thread looks at it between
instructions. A signal that arrives after the last look and before `poll` enters the kernel interrupts nothing, and is handled when the poll ends.

Not seen again in 24 runs of both cells here (2,400 stops), beside six busy loops on 4 cores.

## Decomposition

surfaces: `tools/bst_run_wrapped.py` (`wait_open`), `tools/capture_owner.py`, `tests/unit/test_one_owner_takes_every_signal_of_a_capture.py`
inputs: a signal before the poll, in it and after it; one that another thread takes; no pidfd
track: judgement: signal code

## Required Fix

The wait ends at once for a signal that came just before it: a descriptor that the signal writes to (`signal.set_wakeup_fd`) in the same poll, or the reason why a quarter of a second is allowed, in the test.

## Out of Scope

The length of the poll.

## Acceptance Test

A signal sent between the last instruction and the poll, held there on purpose, is handled within 0.1 s. Mutation: the descriptor left out of the poll.

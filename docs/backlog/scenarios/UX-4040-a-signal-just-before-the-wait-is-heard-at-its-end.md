# UX-4040: a signal that lands just before a capture's wait is heard at the end of it

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** CI on PR 578 (`14cbb4867`, job 161341148183, `new-tests (2)`, Python 3.11, under load), 2026-12-27 | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Flake:** `tests/unit/test_one_owner_takes_every_signal_of_a_capture.py`

**Guard:** `tests/unit/test_a_signal_just_before_a_wait_ends_it.py`

**Raises:** `tools/capture_owner.py`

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

## Outcome (round 346, 2026-12-28) — 🟢 Done

**Premise:** held, and reproduced: with `raise` and `poll` in one C call, no bytecode between them, the wait ran its full length.

The owner makes a pipe and gives it to `signal.set_wakeup_fd`. Python's C handler writes to it in whichever thread takes the signal, and `Owner.polled` polls it beside what the caller waits for. So a signal that
another thread took ends the wait at once as well. Three waits use it: for the build, for its next line and for the log's reader. `POLL_S` stays as the answer where there is no pipe: no descriptor left, or a
caller whose event loop listens already.

### After

`POLL_S` raised to 3 s, so that a wait's own end is no answer:

```text
wait                    with the pipe   without it
for the build           0.0003 s        3.0034 s
for its next line       0.0002 s        3.0035 s
for the log's reader    0.0002 s        3.0035 s
```

```text
$ python -m pytest -n 4 $(grep -lE "capture_owner|wait_open|_read_to_eof|\bbst_run_wrapped\b" tests/unit/*.py)
1177 passed, 6 skipped in 377.35s
```

### Mutations verified red and reverted (8)

| # | mutation | reddened |
|---|---|---|
| S1 | the pipe left out of the poll | 3 failed, 4 passed |
| S2 | its bytes not read: every later wait spins | 1 failed, 6 passed |
| S3 | not given back at the entry's end | 3 failed, 4 passed |
| S4 | taken from a caller that listens | 1 failed, 6 passed |
| S5, S6, S7 | each of the three waits as before | 1 failed, 6 passed, each its own |
| S8 | the pipe itself told as ready | 1 failed, 6 passed |

### Deviation from the Acceptance Test

The cell's bound is 1 s against a wait of 3 s and not 0.1 s against 0.25 s: it tells the two apart on a loaded machine too. The stopped capture's test keeps its 0.1 s.
The waits of a build that is already being stopped are untouched: nothing raises there, and they look every quarter of a second.

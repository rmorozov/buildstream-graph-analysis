# UX-4643: the shim's ack takes a file number another thread holds

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the breaker of round 317 (1 run of 9); CI on PR 630 (job 164098057381), 2026-12-31 | **Serves:** a session reading a red pull request | **Topic:** guards | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py`

## Motivation

```text
test_the_ack_lands_on_a_high_fd_and_the_capture_inherits_no_fd_of_it[25]
tools/vcpu/runcg.py:113: in spawn      os.dup2(w, ack_fd, inheritable=False)
E   OSError: [Errno 16] Device or resource busy
```

Linux refuses `dup2` onto a number that another thread's `open` has been given and has not filled yet. Where the number is already filled, `dup2` closes that
file without a word, which is worse.

## Decomposition

surfaces: `tools/vcpu/runcg.py` `spawn`
inputs: a free number; a number in use; a number an `open` has reserved
gap: the caller names a number in a process whose other threads open files
track: bounded

## Required Fix

`spawn(ack_fd=N)` takes the first free number from N up, in one call to the kernel (`F_DUPFD_CLOEXEC`).

## Out of Scope

A real lab run: only the test passes `ack_fd`.

## Acceptance Test

An ack asked onto a number in use leaves that file as it was, and the ack still arrives.

## Outcome (round 378, 2026-12-31)

**Premise:** held. A thread parked in the `open` of a FIFO holds its number reserved, and the two calls differ:

```text
dup2      [Errno 16] Device or resource busy
F_DUPFD   5 asked 3
```

| # | mutation | reddened |
|---|---|---|
| M1 | `dup2` onto the number, as before | `test_an_ack_asked_onto_a_number_in_use_leaves_that_file_alone` |

**Not shown:** which thread of the worker was opening a file on CI; the log does not say.

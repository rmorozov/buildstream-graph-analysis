# UX-2964: a signal that a helper thread took waits for the main thread's poll

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** #496's CI, twice, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/bst_native_build_tracer.py` · signal

**Guard:** none — open; `tests/unit/test_one_owner_takes_every_signal_of_a_capture.py` is where it goes

## Motivation

The kernel may give a process's signal to any thread that does not block it, and after a SIGSTOP and a SIGCONT it is the first to run.
Python runs the handler on the main thread alone, which hears of it when its poll ends (`POLL_S`, 0.25 s). Two Ctrl-Cs 1.0 to 1.25 s apart
are then under `PAIR_S` and count as one; a third works. A fake `bst` that ignores SIGINT, two presses, the first sent with `tgkill`:

```text
main thread   gap 1.2   second press not counted 0 of 36   handler late by at most 0.000 s
other thread  gap 1.2   second press not counted 9 of 58   handler late by at most 0.245 s
other thread  gap 1.45  second press not counted 0 of 68   handler late by at most 0.250 s
```

A process stopped with a SIGINT queued, whose main thread polls for 1.5 s: the handler was late in 7 of 12 runs with three other
threads, and in 0 of 36 with SIGINT blocked while they start.

## Decomposition

surfaces: every `threading.Thread` a capture starts, in `tools/bst_native_build_tracer.py`, `tools/bga_snapshot.py` and `tools/jobserver`
inputs: a thread that starts a child, which inherits its mask; a signal that comes while a thread starts
gap: a helper thread blocks none of the owner's signals

## Required Fix

A capture's helper threads block SIGHUP, SIGINT and SIGTERM, and what they start does not inherit that mask.

## Out of Scope

`PAIR_S` itself.

## Acceptance Test

A capture stopped, sent a SIGINT and continued handles it within 0.1 s, 50 of 50, and a child that a helper thread starts blocks none of the
three. A mutation that leaves one thread's mask as it was reddens the first (container).

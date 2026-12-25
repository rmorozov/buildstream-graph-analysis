# UX-3669: a lab run ends in a traceback when its meter answers later than 5 s

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** CI on PR 545 (suite 2, job 159988540899, head `67d93f55c`), 2026-12-25 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Flake:** `tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py`

**Guard:** `tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py`

## Motivation

`TestC5aOnRealRuns::test_the_manifests_n_and_t_cap_are_equal_across_the_three_runs_and_every_pid_inherits_the_affinity` failed once, 1 of 5,932 in
that shard. The pull request touches nothing the test runs:

```text
tools/vcpu/lab.py:892 drop_listeners   self.live.control("mark probe")
tools/vcpu/lab.py:826 control          sock.recv(256)     TimeoutError: timed out
```

`control` waits 5 s. The rest of the lab refuses a run with a reason (`Refused`); this one leaves as a bare `TimeoutError`. Why the meter was silent
that long is not known.

## Decomposition

surfaces: `tools/vcpu/lab.py` `control`, `drop_listeners`; the meter's control loop
inputs: a loaded 4-core runner; a meter that is slow, stopped or gone
gap: a silent meter is no refusal, and its cause has no record
track: judgement — the cause first

## Required Fix

A meter that does not answer is a `Refused` that says what the meter was doing, and the test takes it as it takes the lab's other refusals of a
loaded host.

## Out of Scope

A longer wait without the cause.

## Acceptance Test

A meter stopped for longer than the wait: `Refused`, naming it. Mutation: the bare error (red).

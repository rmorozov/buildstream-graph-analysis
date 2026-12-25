# UX-3669: a lab run ends in a traceback when its meter answers later than 5 s

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** CI on PR 545 (suite 2, job 159988540899, head `67d93f55c`), 2026-12-25 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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

## Outcome

**Gap.** Three times in two days on CI (last: PR 545, job 160007314526, `TestC5aOnRealRuns`): `TimeoutError: timed out` out of `Lab.execute`, so
`judged`, which makes a refused run again (`UX-2289`), never saw the run.

**Close.** `Meter.control` raises `Silent`, a `Refused`, after its 5 s. `run_one` refuses that run alone (`refused: ["meter"]`), once its cgroup is dead
and its cache removed. `judged` reads such a run, which has no `harness`, and makes it again. The meter stopped by SIGSTOP as the capture ends, a
0.5 s wait (`test_a_meter_that_answers_too_late...`):

```text
mark: the meter gave no answer in 0.5 s; state T, 0.04 s of CPU, then state T, 0.04 s of CPU
```

After SIGCONT the same meter's next run passes. 759 tests of the 20 files that name `vcpu` pass.

| mutation | red |
|---|---|
| the bare `TimeoutError` | yes |
| `run_one` does not catch `Silent` | yes |
| raised before the run's cgroup is killed | yes |
| the message without the meter's state | yes |
| the silence dropped and the run judged | yes |

CI's ten repeats of the file then met an old race in its helper `alive`: the process went between the signal and the read of its `stat`. It answers
"not alive" now (`test_a_process_reaped_between_the_two_looks...`; red with the old order).

Codex on PR 549: a silent meter kept the run's listener, so each later run on it was refused `err live`. The next `mark` drops it first
(two tests; each of the flag's two writes and the drop itself removed: red).

**Deviation.** The cause is still not known: 5 s was kept, and CI's meter was not reproduced here (3 runs of the class, none silent). The refusal now
carries what tells the causes apart: the meter's state and its CPU time before and after the wait.

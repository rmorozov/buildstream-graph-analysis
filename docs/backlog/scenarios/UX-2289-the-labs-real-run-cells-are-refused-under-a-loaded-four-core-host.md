# UX-2289: the lab's real-run cells are refused under a loaded four-core host

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 226 push-check on 07e7d6275, 2026-12-19 | **Serves:** a session whose push gate runs the lab cells beside the whole suite | **Topic:** guards | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py`, `tests/unit/test_the_sampler_keys_a_tool_by_its_image_after_exec.py`

## Motivation

`make push-check` on 07e7d6275 read `1 failed, 20664 passed`: `TestC5aOnRealRuns` got `['passed', 'passed', 'refused']`.
The same two files at `-n 4` on this 4-core container, interleaved, head by head:

```text
$ pytest -n 4 tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py \
    tests/unit/test_the_accountant_never_runs_more_than_n_virtual_cores.py   # 8 runs per head
65005677a: 3 of 8 runs red (4 cells)   07e7d6275: 2 of 8 red, and 2 of 6 in an earlier loop
```

Five cells of `TestARealRunThroughTheLab` and `TestC5aOnRealRuns` red; the reasons seen are a harness refusal
(`exit` 1, bound 0; a refused point), a C5a table read empty, a C5b suspect `|python3.13` (the runcg shim before its
exec) in place of the online tool, and `pids.json` absent ("the build never started"). One cell alone under four
CPU hogs passed 4 of 4: the load that refuses is xdist neighbours, not CPU alone.

## Decomposition

surfaces: `tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py` (the real-run classes), `tools/vcpu/lab.py` (sampler attribution of the shim)
guards: the census of `lab_root`-style serial cells
gap: the cells assert a verdict the harness may legitimately withhold on a busy host
track: judgement

## Required Fix

Decide per cell: a run the harness refused is `unjudged` for that cell (skip with the refusal named, counted by the
census), or the classes run serially like `Lab root cells`. Separately read whether the sampler may name the shim
before its exec as a tool (the `|python3.13` suspect).

## Out of Scope

The harness bounds themselves; the round 226 Codex rows.

## Acceptance Test

The two files at `-n 4`, 20 runs on a 4-core host, read 0 red, and a mutation that makes every run refused reds the census.

## Progress (round 236, 2026-12-20) — still open

The same two files at `-n 4`, 20 runs each, beside `pytest -n 4 -m "not lab_root" tests/unit` (the rest of the suite):

```text
before            1 of 12 red: C5a flagged nothing
exe on comm       2 of 20, then 3 of 20: C5a x3 (the affine tool read children 0 with procs 3 at c = 3), an
                  accountant charge row with no inv, a refused ['exit']
exe and element   3 of 20: no C5a empty table; 2 x refused ['exit', 'records_window'], 1 x a refused C5a point
                  re-read on any image that does not match comm
```

The C5a and C5b modes were the sampler keying a pid by its fork: the parent seen before its exec kept the stub's
image and environ (`|python3.13`, no element), so its children were counted under another key. `Sampler._sample`
now re-reads exe and element whenever the image does not match comm; `lab.json`'s sampler block carries
`gap_max_s` (0.053-0.065 s in the red runs: the sampler was never starved). Guard:
`tests/unit/test_the_sampler_keys_a_tool_by_its_image_after_exec.py`, 4 cells, 2 mutations red (comm-change only:
1 of 4; element not re-read: 1 of 4).

Left: the harness legitimately refusing a run on a busy host (records window, a C5a point) and one accountant
charge row read without its invocation. The Required Fix's decision (skip with the refusal named, or run serially)
is still to take.

Seen again 2026-12-23, main's test (3.14) at `7fcf16725` (run 51202639846): C5a flagged nothing, the affine tool read
children 0 with procs 2 at c = 2, `gap_max_s` 0.052. So the re-read above does not cover every order of fork and exec.

## Decision

Neither a skip nor a serial step. A refused run judges nothing, so the cell makes it again, warns with what was refused, and
reds when three in a row are refused. A skip would have lost the cell on the hosts that need it, and left the mutation to a
census that only CI reads; this way a harness that refuses every run reds the cell on any host.

## Outcome

The empty C5a table was a defect of the sampler. An exec shows its new image in `/proc/<pid>/exe` before its `environ` is set
up, so a pid read in between had the tool's name and no element, matched its `comm` ever after, and was never asked again:

```text
a tight loop over 1,500 execs: 8,167 of 51,069 reads name the new image and not yet the element
```

`Sampler` now asks a pid again at its next five samples, and at five more after each exec. The cell that found the build "never started" waited 30 s; it
waits 120 s, or until the lab has exited, and says which.

```text
the real-run cells of both files at -n 4, beside the whole suite at -n 4 on 4 cores: 33 of 33 runs green
```

| mutation | reddened |
|---|---|
| the element asked once (main's sampler) | 1 of 5 |
| the pid asked at every sample, 55 ms of CPU for 300 pids against 12 | 1 of 6 |
| every run refused | the cell, after three |

**Not covered:** an exec to the same image that brings another element, once the first is known or the five asks are spent.
Main named it where the comm is not the image's name (`sh` on dash), by asking at every sample; the shim sets the element
before `bwrap`, which execs another image. No refusal happened in those 33 runs, so the second attempt is proven by its own test, not by a real one.

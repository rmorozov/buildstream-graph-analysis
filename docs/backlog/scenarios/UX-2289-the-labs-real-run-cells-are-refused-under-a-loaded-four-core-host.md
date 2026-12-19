# UX-2289: the lab's real-run cells are refused under a loaded four-core host

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 226 push-check on 07e7d6275, 2026-12-19 | **Serves:** a session whose push gate runs the lab cells beside the whole suite | **Topic:** guards | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the cells assert `passed` on a harness built to refuse a lagged run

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

# UX-3726: a lab test judges a run that the harness refused, so a stalled meter reads as a shared cache

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** CI on PR 554 (suite 2, job 160546344775, head `5dead3683`), 2026-12-26 | **Serves:** R4 | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py`

## Motivation

`test_each_run_builds_in_its_own_cache_and_the_run_removes_it` failed, 1 of 8,873 in that shard:

```text
E   AssertionError: /tmp/pytest-of-runner/pytest-0/popen-gw0/test_each_run_builds_in_its_ow0/runs/a/cache
E     - _ow0/runs/b/cache
E     + _ow0/runs/a/cache
Error: the meter's control socket /tmp/bga-vcpu-ndfzrabq/c.sock: timed out
```

The test calls `run_one` directly. A run refused at its `mark` builds nothing, so the environment file still held the first run's cache, and the
assert blamed the cache.

## Decomposition

Input classes: the first run refused; the second refused; `run_one` and `execute`. Surfaces: the direct calls in that one test file.

## Required Fix

Each real run in the file goes through `judged` (`UX-2289`), except where the refusal is what the test asks for.

## Out of Scope

Why the meter is silent (`UX-3727`), the 5 s wait, and what `judged` accepts.

## Acceptance Test

The second run's `mark` refused once: the test passes. Mutation: the direct call (red, as on CI).

## Outcome (round 323, 2026-12-26)

**Gap measured**: a second run whose `mark` raises `Silent` once, with the old direct call, gives CI's failure here: `runs/a0/cache` where
`runs/b0/cache` was asked for (1 failed, 1 passed).

**Close measured**: the same case passes, and the whole file does (`python -m pytest -q -n4`, 85 passed). Six tests now make a refused
run again; the ones that use `execute` do it through `executed`, a new lab for each attempt. The one whose meter is stopped on purpose keeps its direct
call, and so does the one that compares the fixture's bytes, which holds for a refused run too.

**Mutations**: the direct call in the cache test is red in its `silent_mark` case; `executed` that does not try again was green at first, and is red with
`test_a_refused_execute_is_made_again_in_a_new_lab`.

**Beside load** (job 160558564794, run 6 of 10 with six burners): `test_a_stalled_run_names_what_outlived_it` read `stalled: outlived by []`. Its deadline
was 1.5 s from the capture's start, and the build had not begun by then. The deadline now runs from the sleeper's start. A deadline of 0.2 s from the
capture's start is red the same way.

The file's other real-run tests, read for a fixed time that a loaded host can miss. Each delay was forced on both versions of the file, `-n4`:

| test | forced | before | now |
|---|---|---|---|
| `..._answers_too_late_...` | the meter stopped 0.8 s before the mark, whose limit was 0.5 s | red | green: the short limit starts with the stop |
| `..._signal_to_the_lab_mid_run_...` | the marker written in two halves, 1 s apart | red | green: written, then renamed |
| `..._second_meter_on_the_dir_...` | one starved 10 ms period in a life of 0.2 s, 5% against 2% | red | green: that count is planted |
| `..._by_its_host_pid` | the sampler looks 6 s after a capture that lives 5 s | red | green: it lives until it is killed |

Left as they are: the affinity tool's 0.9 s against a sampler whose largest gap was 0.065 s on red runs (`UX-2289`), and the 500 ms start lag, which
`judged` already holds under the harness's own bound (`UX-3382`).

**Deviation**: the stalled test's deadline, and four more, beside the row's own claim: one file, one cause, a loaded host.

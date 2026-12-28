# UX-2753: one test's `--no-progress` silences every later test of its worker

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward, main's CI at `c8243efc6` and `d2772dcd3`, test (3.13), 2026-12-23 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_one_tests_no_progress_silences_no_other.py`

## Motivation

`bga_snapshot.main(["--no-progress", ...])` writes `os.environ["BGA_NO_PROGRESS"]`. `UX-1338` had each test that calls it
set the variable through `monkeypatch` first. #462 added a test that does not, and main's test (3.13) redded in jobs
158376184088 and 158387309963, green on the other three Pythons, where the two files fell to different workers:

```text
$ pytest -p no:xdist tests/unit/test_a_failed_copy_ends_no_other_copy.py tests/unit/test_no_shelling_phase_is_silent.py
FAILED ...::test_a_batch_per_frame / ::test_the_retry_says_it_is_retrying
2 failed, 69 passed in 5.29s
```

## Decomposition

surfaces: `tests/conftest.py`
input classes: the variable absent before the test; set before it
guards: a leaking test and a progress test in one process, in that order

## Required Fix

Every test gets the variable back as it found it, whoever wrote it.

## Out of Scope

Passing `--no-progress` through instead of the environment (`UX-183`'s choice).

## Acceptance Test

The pair above is green with the leaking test left as it is.

## Outcome (round 257, 2026-12-23)

**Premise:** held; reproduced on `34a94bf55` with the pair above.

`progress_switch`, an autouse fixture in `tests/conftest.py`, puts the variable back after each test.

```text
$ pytest -p no:xdist tests/unit/test_a_failed_copy_ends_no_other_copy.py tests/unit/test_no_shelling_phase_is_silent.py
before: 2 failed, 69 passed     after: 71 passed
```

| # | mutation | reddened |
|---|---|---|
| M1 | the fixture leaves a variable that was absent before | the guard, 1 of 1 |
| M2 | the fixture is not `autouse` | the guard, 1 of 1 |

Deviation: `UX-1338`'s `setenv` lines stay; they are now a second hold on the same thing.

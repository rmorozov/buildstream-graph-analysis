# UX-2410: a test file a pull request adds first meets load and the floor Python on main

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the workflow review of 2026-12-19 and its advisor pass (Ruslan's thread "Review agentic workflow cost and speed"; doc https://claude.ai/artifact/4Tzjvg2kazhEvMBWofGuou) | **Serves:** main's push runs, which every lane's catch-up reads | **Topic:** guards | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `test_a_pull_requests_new_tests_meet_load_and_the_floor.py`

## Motivation

13 of 35 CI runs on `main` failed between 2026-12-06 and 2026-12-19 (`gh api .../actions/runs?branch=main&event=push`).
Grepping `FAILED tests/` in each failed job's log, per red run:

| file | red runs | closed since by |
|---|---|---|
| `test_a_minted_pools_books_hold_under_every_fault.py` | 6 (five tests on 3.11 in two of them) | UX-2002, UX-2181, UX-2310 |
| `test_a_makes_own_width_is_a_ceiling_inside_the_pool.py` | 3 | not traced |
| a file the merged pull request itself added (#427: float `sum()` on 3.11, an fd count) | 1 | #433 |
| one file each, five files | 4 | UX-1996 and UX-2003 among them |

Each was repaired after it reached main, a row and a round at a time (rounds 212, 220, 229, #433). 7 of the 13 failed
only in cells the pull request does not run; the rest are load- or timing-shaped tests that passed once on the way in.

## Decomposition

surfaces: `.github/workflows/ci.yml` (a `new-tests` job), `tools/dev_touching.py` or a sibling that lists the test files a diff adds or changes
guards: a diff that adds a test failing one run in ten; a diff that adds a test using a 3.12-only call
gap: admission is one run, one Python, no load
track: judgement

## Required Fix

On a pull request, the test files the diff adds or changes run on the floor Python as well, and repeat N times beside
CPU burners (N and the burner count measured against the six files above, on their pre-fix commits). The whole suite
stays on the primary Python alone.

## Decision

Route:     a `new-tests` job, pull requests only, on the floor Python (a literal, not fromJSON), `fetch-depth: 0`, under `tools/ci_lab_cgroup.sh`; one step pipes `git diff --name-only --diff-filter=d HEAD^1` into `tools/dev_new_tests.py --run`, which selects the test files the diff adds or changes plus those importing a changed `tests/` helper (`dev_touching.select(changed, census=False)`; on the shared-harness `"*"` key, the directly changed test files), then runs them as sequential `python -m pytest FILES -n auto` sessions beside ceil(1.5 x nproc) `while True` burners, up to N times, stopping at the first red or past a D-minute deadline (minimum one run), and prints the runs it managed.
Rejected:  `dev_touching --list` (census floor and module-namers: a spread, not the diff's tests) | `test_*.py` only (UX-2181's bug came in through `tests/minted_fault.py` alone, 595bb5f85 and c7c5083aa) | pytest-repeat (not in the lock), `--keep-duplicates`/`--dist each` (copies of one test run concurrently, a false red `make test` never makes) | stress-ng (not on the runner) | 3.11 in the PR matrix (79 min; reds test_the_pull_request_matrix_is_the_primary_cell_alone)
Files:     tools/dev_new_tests.py; .github/workflows/ci.yml (`new-tests`); tests/unit/test_a_pull_requests_new_tests_meet_load_and_the_floor.py; tests/unit/test_a_docs_only_diff_runs_its_guards.py (a PR_HEAVY set for `new-tests`)
Size:      about 200 lines
Guard:     test_a_pull_requests_new_tests_meet_load_and_the_floor.py: 595bb5f85's names select the minted file, a deleted test file and a conftest-only diff no fan-out; through `_holds`, `new-tests` holds on pull_request not push, on requires-python's floor, calling the tool; burners derive from os.cpu_count()
Mutation:  drop the helper-import edge (claim 1 reds on 595bb5f85); the job on "3.12" (claim 2 reds)
Class:     optimization: 13 of 35 main push runs red 2026-12-06..19, four repair rounds (212, 220, 229, #433); adds about D + 3 min of runner time, off the critical path
Invariant: none; burners reaped in a `finally`
Proof:     none (not systems code)
Split:     one track, parallel with UX-2412 (separate ci.yml regions); `sonnet` at `high`
Replay:    UX-2181 pre-fix 17ddc049c (fix d7c4ae762), deterministic on 3.11; UX-2002 pre-fix f9dac400f (fix 6fe4eebc0), a red rate (1 of 20 at 6 burners on the partial fix), minted file 77.8 s idle here. The container is not the runner: the Acceptance Test is read on the runner too.

## Out of Scope

The full matrix on pull requests (`test (3.11)` ran 79 min on main); deflaking any one file; branch protection (UX-2411).

## Acceptance Test

Replayed on the pre-fix commits of UX-2181 and UX-2002, the job reds on both; with the repeat count set to one and the
floor leg removed, it passes both. Its wall on a diff touching three test files is pasted.

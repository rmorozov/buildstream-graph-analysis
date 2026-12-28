# UX-2412: bst-tests runs the whole suite twice more on every pull request

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the workflow review of 2026-12-19 and its advisor pass (Ruslan's thread "Review agentic workflow cost and speed"; doc https://claude.ai/artifact/4Tzjvg2kazhEvMBWofGuou) | **Serves:** every lane's push-to-green cycle | **Topic:** guards | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_pull_request_runs_what_skips_without_bst.py`

## Motivation

CI on a pull request took a 47.5 min median over 94 completed runs, 2026-12-06 to 2026-12-19 (22 min after UX-995);
excluding docs-only runs the advisor read 50.5 min. On a code run the jobs are `bst-tests (ubuntu-26.04)` 48 min,
`bst-tests (ubuntu-24.04)` 47 min, `test (3.12)` 39 min: `bst-tests` runs the whole `make test`
with bst present (`UX-784`, `ci.yml`), on two images. The suite grew from 17,066 to 20,866 tests in the same window
(junit counts in the logs, the advisor's reading), so the path grows with every round. Pull requests averaged 3.9 CI
runs each.

## Decomposition

surfaces: `.github/workflows/ci.yml` (`bst-tests`), the skip census that names the tests needing bst
guards: a test that skips without bst and is in no pull-request job; a test that runs three times
gap: the job that exists for the bst-gated tests (about 125, the advisor's count, unverified) re-runs all 20,866
track: judgement

## Required Fix

On a pull request `bst-tests` runs the tests that skip without bst (from the skip census) on both images; the whole
suite with bst present stays on push to main. The critical path becomes `test (3.12)`.

## Decision

Route:     keep the pinned `-m bst` step (56) on both events; a pull-request-only step `python -m pytest -m "bst_job and not bst and not lab_root" -n auto -p no:cacheprovider`; `The whole suite, with bst present` gets `if: github.event_name == 'push'`. conftest marks `bst_job` at collection on every item whose skipif reason is in a new BST_JOB_REASONS (a subset of KNOWN_SKIP_REASONS); `pytestmark` covers files that raise the skip in a body or helper; the census hook fails the session when a test skips with a BST_JOB reason carrying neither `bst` nor `bst_job`.
Rejected:  `-m bst` plus a push-only whole suite: the marker set (56 in 27 files) is not the skip set; at least 48 unmarked ids skip without bst (test_the_journey_has_an_answer_key.py 24, test_the_toolchain_axis_is_pinned.py 14, test_the_sysroot_declares_both_axes.py 3, test_the_staged_make_is_the_pinned_one.py 3, test_a_wrapper_row_names_the_fifo_it_read.py 2, three more, test_spine_auto_policy.py by f-string) | selecting from tests/skip_reasons.py alone (cannot resolve runtime-built reasons) | marking them `bst` (grows the pinned tier) | a tool branching on the event (hides the layout from `_holds`; the fallback if a yml edit is refused)
Files:     tests/conftest.py; pyproject.toml (marker); .github/workflows/ci.yml (bst-tests: one step, one `if:`); `pytestmark` lines; tests/unit/test_a_pull_request_runs_what_skips_without_bst.py
Size:      about 130 lines
Guard:     test_a_pull_request_runs_what_skips_without_bst.py: through `_holds`, the whole suite on push only, the lane on pull_request only, the tier on both; every census key naming bst, bwrap, buildstream or staged is in BST_JOB_REASONS or a named exclusion; BST_JOB_REASONS is a subset of the census; a BST_JOB skip without the keyword is a complaint
Mutation:  delete the journey's reason from BST_JOB_REASONS (claim 2 reds); drop the runtime clause (claim 4 reds)
Class:     optimization: PR wall 47.5 min median (94 runs) toward test (3.12)'s 39 min; two whole-suite runs fewer per code run, 3.9 runs per PR
Invariant: none
Proof:     none (not systems code)
Split:     one track, parallel with UX-2410; `sonnet` at `high`

## Out of Scope

Sharding `test (3.12)`; the suite's growth itself; the push run's matrix.

## Acceptance Test

Two pull-request runs on one sha, before and after: the union of test ids run is unchanged, no id runs more than once
per image, and the run's wall is pasted for both. A census entry dropped from the selection reds the job.

## Outcome

On a pull request `bst-tests` keeps the pinned `-m bst` tier (56) and adds `-m "bst_job and not bst and not lab_root"`;
the whole suite with bst present runs on every event but a pull request (push, and the dispatch that checks a lock
commit, which `== 'push'` would have dropped). conftest marks `bst_job` at collection on every skip whose reason is in
`BST_JOB_REASONS` (19 of the census, two excluded by name), and fails a session where such a skip carries neither mark.

### Measured so far (container)

| reading | result |
|---|---|
| `pytest --collect-only -q -m "bst_job and not bst and not lab_root"` | 59 of 21,150 (47 by reason at collection, 12 by mark, one the verifier's busybox case) |
| main's last push: `test (3.12)` skipped against `bst-tests` skipped | 245 against 134: 111, beside 56 + 59 = 115 |
| an unmarked body skip with a lane reason in `pytest tests -m "not lab_root"` | the session fails naming it |

### Mutations verified red and reverted

| # | mutation | reddened |
|---|---|---|
| M1 | the journey's reason out of `BST_JOB_REASONS` | 2 |
| M2 | `tally_lane` dropped from the logreport hook | 1 |
| M3 | the session-end complaint dropped | 1 |
| M4 | the collection clause inert | 1 |
| M5 | the whole-suite `if:` removed | 1 |
| M6 | `bst_job_reason`'s importorskip prefix dropped | 2 |
| M7 | one `bst_job` mark dropped (either file) | 1 |

Codex on #440 (P2): `pytest.importorskip("buildstream...")` skips with a generated `could not import 'buildstream...`
reason that no census set names, so four tests (`test_round16_debts.py` 2, `test_the_kinds_read_carries_the_options.py`
2) ran on no PR job with bst. Marked `bst_job`; `bst_job_reason` counts the prefix, so the session clause reds the next.

Runner reading, `runner:bst-tests`, PR #440 at 7389962c6 against #439's head (the last PR run before):

| job | before (#439) | after (#440) |
|---|---|---|
| bst-tests (ubuntu-24.04) | 55.4 min, whole suite 21299 passed / 134 skipped | 4.4 min: 56 pinned + 59 `bst_job` passed |
| bst-tests (ubuntu-26.04) | 49.8 min | 6.6 min |
| test (3.12) | 36.9 min | 41.2 min (21271 passed / 245 skipped; lab_root 22 / 2) |
| PR wall, push to last check | ~56 min | 42 min |

### The union of ids, read (round 346, 2026-12-28)

One sha, `bb0124fab`: PR 587's run 52314218289 against run 52314218013, dispatched, which runs the whole suite as a push does. A step printed the ids of each report, for that one commit.

| reading | 24.04 | 26.04 |
|---|---|---|
| ids in the whole suite with bst, and skipped | 30,844, 139 | 30,844, 150 |
| ids `test (3.12)` skips and that suite runs | 121 | 110 |
| of those, run by the pull request (64 pinned + 65 `bst_job`) | 109 | 109 |
| of those, run by `bst-patch` (named in `BST_JOB_EXCLUDED`) | 1 | 1 |
| lost | **11** | 0 |
| ids run twice in the job | 0 | 0 |
| `bst-tests`, whole suite and pull request | 102.2 min, 5.8 min | 90.6 min, 5.5 min |

The eleven need a host `ld.gold`. `ubuntu-latest`, which runs the pull request's suite, has had none since it is 26.04, so they ran on main alone. Their two reasons are in `BST_JOB_REASONS` now and their cells marked: the lane collects 76, and the eleven pass here.
Guard: `test_what_skips_without_a_host_gold_runs_on_the_image_that_has_one`; with either reason out it is red (1 failed, 9 passed), and with the mark off the lane collects 66.

20 ids run both in the suite and in a `bst-tests` job, since they have an arm for each host; before, all of them did.
The five failures of both runs are PR 587's own first form of `UX-4181`, fixed there.

The runner half of the Acceptance Test was read on the round's
pull request; f-string reasons (`test_spine_auto_policy.py`) ride a class mark the runtime clause cannot check.

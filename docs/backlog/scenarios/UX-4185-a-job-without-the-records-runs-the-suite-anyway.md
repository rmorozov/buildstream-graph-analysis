# UX-4185: a CI job that cannot fetch the records runs the suite without them

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the merge steward, main's run 52416766118 on `7494b63ef`, job 162142412424, 2026-12-29 | **Serves:** a session reading a red run | **Topic:** guards | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_run_names_the_records_it_read.py`, `tests/unit/test_a_red_the_same_code_did_not_have_is_filed_as_unstable.py`
**Raises:** `tools/dev_records.py`, `tools/dev_red_ledger.py`

## Motivation

A runner could not reach GitHub. `dev_records.py fetch` waited out the connection twice, the step ends in `|| true`, and the suite ran 41 minutes for 42 reds in 12 files, all for want of a record:

```text
00:27:22  python tools/dev_records.py fetch || true
00:29:37  ::error::no records reachable, and no cached copy
00:31:52  ::error::no records reachable, and no cached copy      (make's own fetch)
01:15:13  FileNotFoundError: tests/ci_reference.json is not fetched
```

The same checkout had cloned the branch at 00:26:54 (`* [new branch] records -> origin/records`): the records were on the disk all along.

Run again and green, those 12 files are "unstable" to the red ledger (`UX-4181`), and that says nothing true of them.

## Decomposition

surfaces: `tools/dev_records.py` (`fetch`); `tools/dev_red_ledger.py`; the fetch steps of `ci.yml`, `timing.yml`, `mutation.yml`
inputs: a fetch that fails; one that never answers; a clone that holds the branch, is behind it, or lacks it; a copy already fetched; `--at`; a job that tests and one that publishes
gap: a clone's copy may be behind the branch, and `publish` must not build on it
track: bounded

## Required Fix

A fetch is tried three times, 30 s each, and then the checkout's own copy is read. A job that tests stops where there is none. The ledger holds nothing of this run.

## Out of Scope

The `changes` job's `git ls-remote`, which already stops the run. The adopt jobs keep their `|| true`: `publish` refuses a base that is not the branch's tip.

## Acceptance Test

With a git whose first two fetches fail, or never answer, the third is read. With none that answers, the clone's copy is, and `publish` refuses it once the branch has moved on. No job that tests swallows the step's failure.
The ledger drops an entry of the run and does not write it again.

## Outcome

The fixture is a real bare `origin` with a records branch, a clone of it as the job, and a `git` first on the path whose first fetches fail, or sleep 300 s; the limit is 2 s there. The ledger's case is a made API with two red runs.
This tree, and the same tests over the tools and workflows of `7494b63ef`:

```text
$ python3 -m pytest -n0 -v tests/unit/test_a_run_names_the_records_it_read.py \
    tests/unit/test_a_red_the_same_code_did_not_have_is_filed_as_unstable.py -k "BadNetwork or StaleBase or no_records"
                                                                              7494b63ef  this tree
test_it_is_tried_again[fails]                                                 FAILED     PASSED
test_it_is_tried_again[hangs]                                                 FAILED     PASSED
test_the_checkouts_own_copy_is_read_when_nothing_answers                      FAILED     PASSED
test_a_copy_already_fetched_is_not_waited_for                                 PASSED     PASSED
test_a_job_that_tests_stops_where_the_records_are_missing                     FAILED     PASSED
test_a_swallowed_fetch_failure_refuses_rather_than_drops_a_row                PASSED     PASSED
test_a_cloned_copy_that_is_behind_refuses_too                                 FAILED     PASSED
test_a_run_that_had_no_records_is_not_read_and_its_entries_go                 FAILED     PASSED
7494b63ef:  6 failed, 2 passed, 35 deselected in 74.47s
this tree:  8 passed, 35 deselected in 35.65s
```

At worst a job waits 100 s for its first fetch, and make's second one 30 s; it was 270 s.

`NO_EVIDENCE` in the ledger's tool names the run. It is a list by hand, since a job can no longer reach its suite without the records.

| mutation | reddened |
|---|---|
| one try | both `test_it_is_tried_again` cells, the clone's |
| three tries with a copy at hand | `test_a_copy_already_fetched_is_not_waited_for` |
| no time limit; the hung git not stopped | the `hangs` cell, each |
| the clone not read | `test_the_checkouts_own_copy_is_read_when_nothing_answers`, `test_a_cloned_copy_that_is_behind_refuses_too` |
| `--at` ignored in the clone | green at first; the first of those, once it asks for a commit behind the tip |
| the clone's sha not kept as the base | both |
| `\|\| true` back in `ci.yml`; in `timing.yml` | `test_a_job_that_tests_stops_where_the_records_are_missing`, each |
| the run read again; its entries kept | `test_a_run_that_had_no_records_is_not_read_and_its_entries_go`, each |

**Not covered:** the entries themselves. They go with the first green run of main that carries this.
**Baseline:** one more `S603` in `tools/dev_records.py`, git with fixed arguments as in its `_git`: `subprocess.run` cannot stop git's helper, which holds the pipes.

**Outside review** of `6bd3ae46f`, one finding, fixed: the Outcome had a table written by hand and no run. The run is above.

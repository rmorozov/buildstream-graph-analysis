# UX-4200: the push gate leaves out cheap guards of the very files a diff changes

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** CI on PR 598 (`58051a883`, job 162598135109, `suite (2)`), 2026-12-29 | **Serves:** every lane's push-to-green cycle | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_push_waits_a_bounded_time_for_its_selection.py`

**Raises:** `tools/dev_push_tests.py`: the order and its list are the tool.

## Motivation

PR 598 changes `bga/schemas.py` and `docs/design/architecture.md`. `make push-check` passed on it (11,862 tests), and CI was red on two tests that read those two files:

```text
test_a_key_path_stays_where_it_is_copied.py::test_no_schema_description_names_a_key
test_the_verification_log_is_true.py::TestTheLogIsNotStaleAboutItself::test_nothing_landed_after_the_commit_the_entry_credits
```

`dev_touching.py` selects both. `dev_push_tests.py` then leaves both to CI, because it takes the cheapest files first until 600 s are spent:

```text
$ python3 tools/dev_push_tests.py --base "$(git merge-base HEAD origin/main)" --budget 600 --list | grep -cE 'key_path_stays|verification_log'
0
$ grep -E 'key_path_stays|verification_log.*: [0-9]' tests/ci_reference.json
    "tests/unit/test_a_key_path_stays_where_it_is_copied.py": 7.17,
    "tests/unit/test_the_verification_log_is_true.py": 4.2,
```

So 11 s of tests were left out, and CI had to run again.

## Decomposition

surfaces: `tools/dev_push_tests.py`, `tests/unit/test_a_push_waits_a_bounded_time_for_its_selection.py`
inputs: a diff of a document, of the schemas, of a module that many tests name; a selection over the budget
track: judgement: the order in which the budget is spent

## Decision

The order was chosen on what CI caught and not on the one example. Of the last 300 red pull request runs, 117 name failing test files (182 of them), the first of 3 October.
[`red_runs.tsv`](../../audits/data/round-355/red_runs.tsv) holds each run's id, head, base and failing files, and `replay.py` beside it replays them on their own trees and diffs, with the records at `89841a789`:
how many failing files does the push gate run, and how many runs does it see whole? 66 of the runs are later than the budget (`UX-2692`).

```text
$ python3 docs/audits/data/round-355/replay.py
order inside 600 s                     all runs: files, whole     since the budget  PR 598
cheapest first                                 50/182, 36/117        21/117, 13/66  0/2
aim per second, no list                        55/182, 36/117        25/117, 13/66  1/2
repeat reds, then cheapest                     74/182, 47/117        42/117, 23/66  1/2
repeat reds, then most paths named             76/182, 47/117        44/117, 23/66  1/2
repeat reds, then aim per second               78/182, 48/117        45/117, 24/66  2/2
dev_push_tests.within, as shipped              78/182, 48/117        45/117, 24/66  2/2
named by no changed path, since the budget: 57 files
```

"Cheapest first" is the order before, "repeat reds, then aim per second" the one taken. The order was chosen on these same runs, so the next ones may gain a little less.

- **Aim**: a changed path that chose N test files gives each 1/N. `bga/schemas.py` chooses 129 files and says little of each; `docs/design/architecture.md` chooses 22.
- **Repeat reds**: ten files that reddened pull requests of two or more branches before and cost 86 s together, some of which no diff names (`test_a_run_row_carries_its_model_and_cost.py`: 10 branches, 0.03 s).
  In the replay the list at each run holds only what runs of other branches, created earlier, had reddened: no run sees its own or a later failure.
- **What no order reaches**: 57 of the 117 later failing files are named by no changed path, and the costly ones do not fit. They stay with CI.

## Required Fix

The budget is spent first on the tests that guard the changed files themselves, and only then on the cheapest of the rest.

## Out of Scope

The size of the budget (`UX-2692`).

## Acceptance Test

For the diff of PR 598 the selection holds both files and stays inside the budget. Mutation: the order by cost alone (red).

## Outcome (round 355, 2026-12-29)

The gap, on the tree of PR 598's red commit (`58051a883` against `a4f2cbab5`, 77 changed files): neither file is selected. The close, on the same tree and budget:

```text
before   558 files, 600 s   neither
after    434 files, 600 s   test_a_key_path_stays_where_it_is_copied.py, test_the_verification_log_is_true.py
```

The push gate runs fewer of the many files under a second for it, and sees 24 of the 66 later red runs whole instead of 13: about one repeated CI run in six is saved.

The list, by `python3 docs/audits/data/round-355/repeat_reds.py`:

```text
300 red runs, 2026-09-05 to 2026-12-29
 16 branches  13.13 s  tests/unit/test_a_run_is_priced.py
 10 branches   0.03 s  tests/unit/test_a_run_row_carries_its_model_and_cost.py
 10 branches   0.08 s  tests/unit/test_the_review_has_a_cadence.py
  6 branches   5.78 s  tests/unit/test_a_key_path_stays_where_it_is_copied.py
  4 branches  25.15 s  tests/unit/test_a_record_cites_reachable_commits.py
  3 branches   0.18 s  tests/unit/test_a_generated_project_builds.py
  2 branches   4.62 s  tests/unit/test_a_reader_sees_labels_not_keys.py
  2 branches   0.05 s  tests/unit/test_an_interrupt_in_any_stop_leaves_a_final_row_naming_a_row_that_exists.py
  2 branches   9.64 s  tests/unit/test_the_capability_census_discriminates.py
  2 branches  27.83 s  tests/unit/test_the_loop_stays_fast.py
```

**Mutations**, each red on the guard:

```text
the order by cost alone       1   aim without the cost          1   repeat reds not first     1
a listed file renamed         1   every reason weighs the same  1
```

"Aim without the cost" was green at first: the one dear file did not fit the budget in any order. The second budget of the cell was added.

**Deviation:** the Required Fix names only the tests of the changed files. The replay showed that this alone gains little (25 files for 21), and that the files that redden again and again gain most, so both are in.

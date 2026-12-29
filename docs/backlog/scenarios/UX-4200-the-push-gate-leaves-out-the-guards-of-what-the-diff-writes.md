# UX-4200: the push gate leaves out cheap guards of the very files a diff changes

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** CI on PR 598 (`58051a883`, job 162598135109, `suite (2)`), 2026-12-29 | **Serves:** every lane's push-to-green cycle | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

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

## Required Fix

The budget is spent first on the tests that guard the changed files themselves, and only then on the cheapest of the rest.

## Out of Scope

The size of the budget (`UX-2692`).

## Acceptance Test

For the diff of PR 598 the selection holds both files and stays inside the budget. Mutation: the order by cost alone (red).

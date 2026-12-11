# UX-2120: a deleted test file empties the touching sweep

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** lane F (UX-2018) at `make push-check`, 2026-12-11 | **Serves:** the contributor whose diff deletes a test file | **Topic:** guards | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_deleted_test_file_is_not_selected.py`

## Motivation

UX-2018 deletes `tests/unit/test_a_musl_hook_is_tagged_musllinux.py`. `dev_touching.py` reads it in
`git diff --name-only <base>`, takes "a changed test file runs itself" and hands it to pytest, which stops collection
on the missing path:

```text
349 test file(s) name the 32 changed file(s); running them.
4 workers [0 items]
ERROR: file or directory not found: tests/unit/test_a_musl_hook_is_tagged_musllinux.py
make: *** [Makefile:76: push-check] Error 5
```

So any diff that deletes a test file cannot pass `make push-check`, and the other 348 files never run.

## Required Fix

`select()` skips a changed test path that no longer exists.

## Out of Scope

Non-test modules the diff deletes: their tokens still select the files that name them, which is wanted.

## Acceptance Test

A deleted test path is absent from the selection; a changed one still selects itself. Mutation: drop the existence
check, and the first reds.

## Outcome

| mutation | `tests/unit/test_a_deleted_test_file_is_not_selected.py` |
|---|---|
| none | 2 passed |
| drop the existence filter in `select()` | 1 failed, 1 passed |

`make push-check` on UX-2018's branch then ran the 348 files instead of collecting 0 items.

# UX-3667: an open was missing from the log once, with two processes on one storage

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the merge steward, 2026-12-25, CI on PR 540 (suite 1, job 159932307728, head `5c041c0b8`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Flake:** `tests/unit/test_an_open_is_recorded_whoever_is_in_the_hook.py`

**Guard:** `tests/unit/test_an_open_is_recorded_whoever_is_in_the_hook.py`

## Motivation

`test_two_processes_on_one_storage_are_both_recorded[relative]` failed once in CI with `1 gone, 0 nobody opened`: `/usr/c00830` was opened and is
not in the log. That pull request does not touch the hook. On main `575cab9e8` here it failed 0 of 160 runs, five attempts in each: 40 alone, 120 ten
at a time. The cause is not known. A lost open can make a dependency that was used read as never opened.

**Second sighting**, 2026-12-25, main `aa8cbf58f`, bst-tests on 24.04, job 160230973669, the same test and case: 4 of 4,000 opens gone. Its commit does not touch the
hook. Here 0 of 72 runs, 12 at a time.

## Decomposition

surfaces: `tools/native_trace/hook.c` (the shared table of names a sandbox's processes write)
inputs: two processes on one storage, relative and absolute names, a loaded 4-core runner
gap: a rare loss, seen twice, with no reading of where the row went
track: judgement — the cause first

## Required Fix

The loss is reproduced and its cause named; then an open is in the log or counted as lost.

## Out of Scope

A retry in the test.

## Acceptance Test

A pause at the step found red before the fix and green after; the test 0 of 500 under load.

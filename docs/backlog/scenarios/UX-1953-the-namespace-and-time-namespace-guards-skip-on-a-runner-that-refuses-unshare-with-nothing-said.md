# UX-1953: the namespace and time-namespace guards skip on a runner that refuses unshare, with nothing said

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the round-210 verifier on UX-1864 (5da887cea), 2026-12-06 | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

The r7 live, foreign-/proc, four timens and the CLONE_NEWPID guards `pytest.skip` when `unshare` is refused, inside
the test body, where the skip census (`report.when == "setup"`) does not count them. ubuntu-latest ships
`kernel.apparmor_restrict_unprivileged_userns=1` and the `make test` job sets no sysctl, so on CI the mutations
those guards falsify (the timens subtraction in hook and token, the start split) have no guard at all.

## Decomposition

surfaces: `.github/workflows/ci.yml`'s test job, or the skips' placement for the census
guards: a CI run lists the namespace guards passed, not skipped
track: judgement - set the sysctl in the test job (as `ci.yml:1221` does for bst) or count body skips

## Required Fix

On CI the namespace guards run, or their skip is counted and declared.

## Out of Scope

Hosts with no user namespaces at all.

## Acceptance Test

A pull-request run of `tests/unit/test_an_end_closes_only_the_process_it_names.py` reports 0 skipped for the timens
and r7 cases. Mutation: the sysctl step removed (skipped, red at the census).

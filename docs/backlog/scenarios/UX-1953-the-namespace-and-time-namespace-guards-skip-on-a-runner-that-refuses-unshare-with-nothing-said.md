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

## Decision

The session's, 2026-12-22, on main 64df99f03 (round 242, lane U).

- The premise moved: `ci.yml`'s `test` and `new-tests` jobs set the sysctl since `UX-1857` ("Allow a user namespace to
  mount"), so the guards can run. What is left is that a body skip is still counted by nobody: `tally` puts it in
  `_BODY_SKIPS` and only a `lab_root` run reads that.
- Under `BGA_EXPECT_DEV` (CI alone) a whole run's `census_complaints` also reads the body skips whose reason is a
  refused namespace. The named reasons are a frozenset beside `KNOWN_SKIP_REASONS`; the bound for each is what a
  non-root runner with the sysctl skips, 0 unless that runner is measured to need more.
- Off CI nothing changes: a developer's host may refuse namespaces.

Declined: turning every body `pytest.skip` into a `skipif` mark (each probe runs at import, on every collection).

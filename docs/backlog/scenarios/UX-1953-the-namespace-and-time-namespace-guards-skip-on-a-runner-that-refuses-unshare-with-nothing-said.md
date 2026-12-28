# UX-1953: the namespace and time-namespace guards skip on a runner that refuses unshare, with nothing said

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the round-210 verifier on UX-1864 (5da887cea), 2026-12-06 | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_refused_namespace_skip_is_a_census_complaint.py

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

## Outcome (round 242, 2026-12-22)

`tests/conftest.py`: `NAMESPACE_SKIP_REASONS` (7) and `namespace_complaints`, which `pytest_sessionfinish`
adds to a whole run's complaints under `BGA_EXPECT_DEV`. Bound 0 for each.

**The bound, measured.** The 15 files that declare a namespace reason, as uid 65534 (`setpriv`; `unshare -Urm`
and `-Urpf` allowed, `-m` and `-pf` refused), `BGA_EXPECT_DEV=1`, on a copy of the tree:

```text
1 failed, 1465 passed, 23 skipped      (the 1 is UX-2060's `_setup`, fixed there)
  1 call   chown to a second uid needs root
  2 call   no real capture in this tree
  4 setup  needs root, unshare -m, setpriv, nsenter and a hidepid proc mount
  2 setup  this host cannot make a time namespace (CAP_SYS_ADMIN)
 14 setup  unshare cannot unmount /proc on this host
```

No namespace reason skipped in a body. CI's last main log (253 skipped) prints no reasons, so it was not read.

**Gap and close.** `pytest tests -o python_files=test_an_end_closes_only_the_process_it_names.py`, under a
real refusal (`unshare -Ur`, then `0 > /proc/sys/user/max_{user,pid,time,mnt}_namespaces` inside it):

```text
BGA_EXPECT_DEV=''   326 passed, 8 skipped   rc 0       (the gap: what BGA_EXPECT_DEV=1 gave before)
BGA_EXPECT_DEV=1    326 passed, 8 skipped   rc 1
  4 test(s) skipped in their body for 'this host cannot make a time namespace (CAP_SYS_ADMIN)': ...
  2 test(s) skipped in their body for 'unshare cannot make a pid namespace on this host': ...
namespaces allowed, BGA_EXPECT_DEV=1: 332 passed, 2 skipped (no real capture)
```

The guard stands a refusing `unshare` on `PATH` in for that kernel limit.

| mutation | guard (10 cells) |
|---|---|
| namespaces refused (the sysctl step removed) | census red, rc 1 (above) |
| `pytest_sessionfinish` drops the call | 1 failed |
| the pid-namespace reason dropped from the set | 2 failed |
| the `BGA_EXPECT_DEV` gate removed | 1 failed (off CI) |
| reads `_SKIPS`, not `_BODY_SKIPS` | 1 failed |
| a bound of 4 in place of 0 | 8 failed |

A `skipif` for a refused namespace is a setup skip, counted by the census as before at its declared count plus 8:
the `/proc` and time-namespace cells above stay skipped on a non-root runner, declared.

**Review:** the nested run was single-process alone, so a census lost under xdist, CI's mode, stayed green. A `-n 2` run
is a cell now; dropping the complaint where `numprocesses` is set reds it (1 of 11).

**Deviation:** none; the bound of 0 is read as a non-root uid here, and first on a GitHub runner by the pull request.

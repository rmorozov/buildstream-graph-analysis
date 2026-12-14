# UX-2065: a relay whose sub-pool cannot open leaks its empty pipe into the command

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-2059 | **Found by:** round 219 breaker check on 7399da0e6, 2026-12-13 (/tmp/claude-0/b8.lNMY/h/fdprobe.py); pre-existing on 7938cc2a0 and 2b044134f | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started

## Motivation

`bga-token relay 8 --style pair -- /bin/true` at soft `ulimit -n` 6, FIFO vault `+++`: strace reads
`pipe2([4, 5], 0)`, `openat("/proc/self/fd/4") = -1 EMFILE`, then `execve /bin/true` with fds 4 and 5 open. The
command ends rc 127 (`libc.so.6 ... Error 24`) where plain `/bin/true` ends rc 0; the vault stays at 3. `pipe(p)` has
no O_CLOEXEC, and the "jobserver unavailable" branch closes p only when `r.own >= 0`. J3': no build fails that
plain make completes; the command should inherit only its pool.

## Decomposition

surfaces: token.c `relay_main`'s sub-pool setup and its uncapped fallback
input classes: soft limits 4-8; stdio closed sets; `--style pair` and `fifo`
guards: the placement cell reading the command's /proc/<pid>/fd at the failing limit
track: judgement - close p on every uncapped path, or open it O_CLOEXEC

## Required Fix

Every uncapped path out of `relay_main` closes the sub-pool pipe before the command runs.

## Out of Scope

- Limits below the command's own startup need: declined, the command fails there under plain make too.

## Acceptance Test

`relay 8 --style pair -- /bin/true` at soft limit 6 ends rc 0, the command's fds are stdio and the vault only, and
the vault stays at its seed.

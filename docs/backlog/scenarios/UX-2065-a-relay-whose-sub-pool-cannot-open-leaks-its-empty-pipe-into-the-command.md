# UX-2065: a relay whose sub-pool cannot open leaks its empty pipe into the command

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** UX-2059 | **Found by:** round 219 breaker check on 7399da0e6, 2026-12-13 (/tmp/claude-0/b8.lNMY/h/fdprobe.py); pre-existing on 7938cc2a0 and 2b044134f | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_relay_whose_sub_pool_cannot_open_hands_on_only_its_pool.py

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

## Outcome (round 228, 2026-12-18) — 🟢 Done

**Premise:** held. Container, 4 cores, Python 3.13, gcc 13.3, the staged 4.2.1, 4.3 and 4.4.1 shims; base `3f39e7b10` (main after PR
349).

### The gap, measured

```text
# bga-token relay 8 --style pair|fifo -- <static fd lister>, FIFO vault `+++`, soft RLIMIT_NOFILE 4..9
soft 6  pair  rc 0  fds 0 1 2 3 4 5   vault 3      (4 and 5: the sub-pool pipe that never opened)
soft 6  fifo  rc 0  fds 0 1 2 3 4 5   vault 3
soft 4,5,7,8  fds 0 1 2 3             soft 9: the sub-pool opens (0 1 2 4 5 8, its pair)
# the guard on base, a dynamic lister: 2 failed, 6 passed ([6-pair], [6-fifo]: rc 127, libc.so.6 EMFILE)
```

At soft 6 `pipe(p)` takes 4 and 5, the `/proc/self/fd/4` open fails EMFILE, and the "jobserver unavailable" branch
closed nothing; a dynamic command then had no fd left for libc.

### After

```text
soft 6  pair|fifo  rc 0  fds 0 1 2 3  vault 3
python -m pytest -q tests/unit/test_a_relay_whose_sub_pool_cannot_open_hands_on_only_its_pool.py   8 passed in 0.25s
```

Every uncapped exit of `relay_main` closes L, the sub-pool's own description, the pipe and the fifo offer before
`relay_uncapped`.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | the six closes removed | 2 of 8: `[6-pair]`, `[6-fifo]` |

Soft 4 is left out: the vault on 3 leaves a dynamic command no fd for libc, as under plain make (Out of Scope).

### Deviation from the Required Fix

None.

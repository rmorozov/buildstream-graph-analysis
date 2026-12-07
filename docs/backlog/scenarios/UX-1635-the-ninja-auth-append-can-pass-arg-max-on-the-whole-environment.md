# UX-1635: the ninja auth append can pass ARG_MAX on the whole environment

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1551` | **Found by:** the round-185 `UX-1551` verifier, 2026-12-04 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_wrapped_ninja_runs_where_bare_ninja_runs_at_the_exec_limit.py`

## Motivation

`UX-1551` bounds the ninja wrapper's appended auth by execve's per-string limit (MAX_ARG_STRLEN), not by ARG_MAX,
the bound on argv and environment together. The verifier padded the environment with other variables beside a short
MAKEFLAGS (`argmax2.py`, round-185 scratchpad): a window of 197 bytes exists where bare ninja 1.13 runs and wrapped
ninja exits 126 (`Argument list too long`). Pre-existing: `UX-1513`'s append had the same window.

## Decomposition

surfaces: `bga_ninja_auth` in `tools/jobserver/client/wrappers/_common.sh`
guards: a wrapped ninja at the largest environment bare ninja runs with exits 0
gap: the append is bounded per string, not on the total
track: judgement

## Required Fix

When the appended auth would take argv plus environment past ARG_MAX, ninja runs on MAKEFLAGS as given and it is said,
as `UX-1551` does past the per-string limit.

## Out of Scope

The per-string bound (`UX-1551`); other wrappers' argv growth.

## Acceptance Test

`argmax2.py`'s largest padding at which bare ninja exits 0: wrapped exits 0 there, read off the run's exit status.
Mutation: the total-size check removed (red).

## Outcome (round 194, 2026-12-04) — 🟢 Done

**Premise:** held — the append was bounded per string only, and the environment's total is ARG_MAX's too.

### The gap, measured

```text
t1635.py (scratch): ninja 1.13 (`jobserver_peak.client`), MAKEFLAGS "-j4 --jobserver-auth=fifo:<3031-byte path> -- V=x",
the environment padded; bare ninja's largest padding found by halving to 64 bytes: 2077696
padding 2076696 (1000 under): bare rc 0; wrapped, before: rc 126
  "ninja: 774: exec: .../real/ninja: Argument list too long"
```

The wrapper appended a 3048-byte auth to an environment bare ninja had 1000 bytes of room left in.

### After

```text
padding 2076696: wrapped rc 0, MAKEFLAGS as given, stderr "MAKEFLAGS with our auth takes argv and the environment
  past execve's ARG_MAX: ninja reads MAKEFLAGS as given"
padding 1977696 (100000 under): wrapped rc 0, our auth appended
test_a_wrapped_ninja_runs_where_bare_ninja_runs_at_the_exec_limit.py: 6 passed in 10.69s
the files naming ninja and the wrappers: 588 passed in 91.20s
```

`bga_fits` forks once and execs this shell with MAKEFLAGS as it would be and `$real` twice before the args, at least
the bytes and pointers the tool's exec takes; when that exec fails, MAKEFLAGS stays as given and it is said, as past
the per-string limit. The fork is paid only where an auth is appended (a ninja 1.13 under a ` -- `).

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| A1 | the probe skipped (`if false`) | the padded run: rc 126, `Argument list too long`: 1 failed |
| A2 | the probe always failing (`if true`) | the appended runs at room: 2 failed (the variable-auth row, the 100000-under row) |

### Breaker, answered

| finding | answer |
|---|---|
| an exported `BASH` chose the probe's shell (rc 127 read as "past ARG_MAX"); `BASH_ENV` ran in it | the probe execs `/bin/sh`, its output discarded; `test_the_size_probe_runs_no_shell_the_environment_names`, `${BASH:-/bin/sh}` restored: 1 failed |
| a `#!` tool whose interpreter path is 230 bytes: the probe said fits, the exec failed | the probe carries 256 more bytes (BINPRM_BUF_SIZE); unguarded, read against the breaker's `edge3.py` shape only |

The verifier found the guard blind to the probe's argv and filename terms (a `/bin/true "$@"` probe stays green):
its run is 1000 bytes under bare ninja's limit with a 3048-byte append, so only the environment term decides.

### Deviation from the Required Fix

The Acceptance Test's run is 1000 bytes under bare ninja's largest padding, not at it: the wrapper's own exec (its
shebang's interpreter and path) and its three exported `BGA_*` variables take room bare ninja does not.

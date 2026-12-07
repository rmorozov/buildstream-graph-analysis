# UX-1954: a filter that refuses waitid hangs bga-token's reap where wait4 still works

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker on #401 (`89c1c55a`, brk401), 2026-12-07 | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** test_a_refused_waitid_reaps_by_wait4.py

## Motivation

UX-1864's `reap()` returns -1 on a failed `waitid`, so under a seccomp filter that refuses waitid with EPERM or
ENOSYS and allows wait4 the zombie is never reaped: brk401 measured `run` hung 5/5 and `dtlto`/`run` holding a
6-token FIFO lost 4 tokens per run; base (waitpid) rc 0. No shipped profile known to do this (Docker allows both).

## Decomposition

surfaces: `reap()` in `tools/jobserver/client/token.c`, shared by `run`, `relay_main` and `dtlto`
guards: waitid refused by EPERM and ENOSYS, traced and untraced, `run` and `relay`
track: bounded - fall back to waitpid

## Required Fix

On EPERM or ENOSYS from waitid, `reap()` reaps by waitpid as before UX-1864 and writes its END with no `start=`
(unknown, never different). Restores: "no hang on any exit path" and "the distributor's tokens are all returned".

## Out of Scope

A KILL or TRAP filter on waitid (SIGSYS): no fallback runs after the kernel kills the caller.

## Acceptance Test

`run` and `relay` under a waitid-refusing filter return the child's status within 20 s; traced, one reap END with
the child's exit and no start. Mutation: the fallback removed (hangs, red).

## Outcome

Gap measured — the guard with the fallback mutated out (`if (1) return -1;` path), `pytest -n0 tests/unit/test_a_refused_waitid_reaps_by_wait4.py`:

```text
8 failed in 175.37s   (every case: "run hung" / "relay hung with waitid refused", 20 s timeout)
```

Close measured — `reap()` falls back to `waitpid` on EPERM/ENOSYS and writes the END with no start; same command:
`8 passed in 3.96s`. Restores: "no hang on any exit path"; the tokens of a `run`/`relay`/`dtlto` holder go back.

| mutation | reddened | count |
|---|---|---|
| fallback removed: `if (1)` before `return -1` | every case hangs | 8 failed |
| fallback END carries `start=1` | the traced cases | 4 failed, 4 passed |

Deviation: `dtlto` shares `reap()` but is not in the guard (it needs a link); a KILL/TRAP filter on waitid still
SIGSYSes, out of scope.

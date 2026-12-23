# UX-3181: recc gives its token back while casd compiles on the same host

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-2218`'s reading, round 282, 2026-12-23 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_recc_keeps_its_token_while_casd_compiles_here.py`

## Motivation

`RECC_USE_JOBSERVER` returns the job's slot while recc waits on `Execute()` (`recc/executioncontext.cpp:947`, buildbox
1.4.7). In a sandbox on this host `Execute()` is buildbox-casd running the compile on this host, so make starts another
job on the returned slot, and so on. 4 vCPU container, examples/19 without `RECC_CACHE_ONLY`, 257 units, `--jobserver auto`:

```text
RECC_USE_JOBSERVER  compilers at once  recc at once  giant.bst s  pool's books
unset                               4             5         41.8  balanced
1                                  13           131         50.5  surplus 1, not balanced
unset, jobserver off                7             5            -  -
```

Compilers and reccs: the most in a 20 Hz read of `/proc`, host-wide.

## Decomposition

surfaces: `tools/native_trace/bwrap_shim.py` `build_shim_argv`
inputs: the variable set, absent, and set in a recc.conf; a sandbox in the pool, a pinned one
journey: a project that shares its compile cache turns the jobserver on
gap: a second client writes the pool's FIFO for work the host still does
track: judgement

## Decision

`Route:` a sandbox that joins the pool gets `RECC_USE_JOBSERVER` empty. The shim wraps local sandboxes only, and there
`Execute()` is this host's casd.
`Rejected:` `--unsetenv`: a recc.conf in the sandbox still turns it on; the environment is parsed after it, and empty is off.
Counting recc's own writes in the ledger: the books would balance and the host still run 13 compilers on 4 slots.
`Files:` `tools/native_trace/bwrap_shim.py`, `tests/unit/test_recc_keeps_its_token_while_casd_compiles_here.py`,
`docs/guides/jobserver.md`
`Guard:` the shim's argv for a joined and a pinned sandbox, over the variable set and absent
`Mutation:` never set; always set; `"0"` in place of empty; `--unsetenv`
`Class:` product
`Invariant:` a compile that runs on this host is held by one token of the pool, whoever its parent is
`Proof:` a real `bst` build of the table's second row, with the fix: at most the slots' compilers, the books balanced

## Required Fix

The Decision's route.

## Out of Scope

A farm, where returning the slot is right (`UX-3182`). A sandbox outside the pool keeps the project's own setting.

## Acceptance Test

The table's second row reads as its first, and the guard reddens on each mutation.

# UX-2220: a dead bst's refund waits for its own-session sandboxes

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2213 | **Found by:** breaker on the MVP merged head a75507c63, 2026-12-15 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`kill -9` of bst's pid alone, an OOM kill or a C-extension crash runs no `kill_proc`, so the audit refunds bst's
tokens while its own-session sandboxes keep building: 6 recipe jobs at ceiling 4, final `balanced false`
(`mkkill.sh ... KILL 2.0`, real 2.8.2 `_run_buildbox`, reproduced twice). `UX-2210`'s Invariant names it as an
exception beside bga's `killpg`; this row closes all three.

## Decomposition

surfaces: the tracer's process setup, the PoolController's leak audit
guards: a bst SIGKILLed with sandboxes running refunds only after the last one exits
gap: the refund is keyed on bst's pid, not on its descendants
track: judgement: bga as `PR_SET_CHILD_SUBREAPER` holding the refund until reparented orphans exit, or a cgroup

## Required Fix

Hold a dead bst's refund until its own-session descendants are gone; then drop the exceptions from `UX-2210`'s
Invariant.

## Out of Scope

A sandbox that escapes bga's process tree (remote execution).

## Acceptance Test

bst `kill -9`'d 2 s into a run of 8 makes on the vault: recipe concurrency stays <= ceiling and the final row is
balanced (container).

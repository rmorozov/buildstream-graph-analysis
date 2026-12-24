# UX-3200: two sandboxes of one shim pid read as one outside the recc block

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the breaker's design pass on round 283, 2026-12-23 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/bst_native_build_tracer.py` · identity

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A capture whose host reuses a shim's pid has two sandboxes with one `inv=`. Since `UX-1973` the `recc` block tells them apart by the
row's `started_monotonic`. Every other fold still keys on the pid: under a project-wide `build-root` both sandboxes' processes read as
the build root's name, where before they all read as the last row's element. Both are wrong. In
`tests/unit/test_a_recc_counter_lands_on_its_own_sandbox.py`'s collision fixture:

```text
recc         a.bst 3 invocations, b.bst 6
by_element   {"buildstream-build": 29}
```

## Decomposition

surfaces: `Plane2Fold`'s naming of a record, `_without_the_shared`, `_reused_shim_pids` in `tools/bst_native_build_tracer.py`; the
opens, the cpu windows and `sandbox_daemons`
inputs: two and three sandboxes of one pid, named by commands, by project and by neither; rows older than `started_monotonic`
journey: read a long capture on a host with a small `pid_max`
gap: a sandbox's identity is a number that comes back
track: judgement

## Required Fix

A record is named by the row whose window holds it, once, before any fold reads it.

## Out of Scope

The `recc` block (`UX-1973`).

## Acceptance Test

The collision fixture reads a.bst and b.bst in every per-element block, and a mutation naming a record by its pid alone reddens it.

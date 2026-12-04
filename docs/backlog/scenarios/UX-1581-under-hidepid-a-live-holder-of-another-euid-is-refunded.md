# UX-1581: under `hidepid=2` a live holder of another euid is refunded

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1547` | **Found by:** the round-185 opus verifier of `UX-1547` at `845046e2e`, 2026-12-04 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

On a `/proc` mounted `hidepid=2`, another euid's process is not listed at all, so `UX-1547`'s scoped unknown never
sees it: the sandbox's pid 1, ours, vouches for the namespace and a live root holder in it is judged gone. Measured
by the verifier in `unshare -m` with `mount -t proc -o hidepid=2 proc /proc`:

```text
unknown=[] members[ns]=[1] gone=True        # the holder alive
```

## Decomposition

surfaces: `_pid_namespace_members` in `tools/jobserver/audit.py`
guards: a live holder hidden by `hidepid` is not refunded
gap: the scan cannot tell a hidden process from an absent one
track: judgement (read the mount's `hidepid`, or count the namespace's processes another way)

## Required Fix

A scan of a `/proc` that hides other users' processes vouches for no namespace those processes could be in.

## Out of Scope

The scan's cost (`UX-1582`).

## Acceptance Test

A `/proc` mounted `hidepid=2` (or the harness's model of one) with a live root holder in the sandbox: no refund.
Mutation: the hidepid check removed (red).

## Outcome

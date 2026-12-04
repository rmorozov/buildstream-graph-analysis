# UX-1582: a scan reads every other-euid `/proc` entry twice

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1547` | **Found by:** the round-185 opus verifier of `UX-1547` at `845046e2e`, 2026-12-04 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`UX-1547` dropped the uid filter, so each other-euid entry now costs a refused `readlink` plus a status read, where
one `stat` skipped it. The verifier's reading, per `_pid_namespace_members` call:

```text
1000 root sleeps:      base 1.6 ms   head 28.7 ms
148 /proc entries:     base 0.2 ms   head 1.7 ms
```

The `UX-1547` hold answer adds a `stat` read per entry (its start, read first) and one more per same-depth parent of
a blind process. Beside the cost, a safe-direction delay: with a sandbox's pid 1 blind and a root container beside
it, a blind process at the container's top places nothing, so dead holders at small inner pids are withheld until
the container exits.

## Decomposition

surfaces: `_scan_one` and `_pid_namespace_members` in `tools/jobserver/audit.py`
guards: a scan's cost per entry, measured
gap: no bound on the scan's cost against the host's process count
track: judgement (skip entries at this depth before reading `ns`, from `stat`'s field or the status alone)

## Required Fix

A host-namespace entry of another euid costs no more than it did before `UX-1547`; a nested one is still read.

## Out of Scope

`hidepid` (`UX-1581`).

## Acceptance Test

1000 root sleeps: a scan within 2x the base's 1.6 ms, on the same machine. Mutation: the early skip removed (red).

## Outcome

# UX-1550: the hook writes a process's opens only at exit, so opens made before an exec are lost

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1522` | **Found by:** the round-184 `UX-1522` track | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

The `LD_PRELOAD` hook writes a process's opens when the process exits. A wrapper that opens the fifo and then `exec`s
clang replaces the image before the exit write, so its opens stay invisible. The round-184 `UX-1522` track recorded the
hook dropping opens made before `exec` (commit `90d828670`, "written only at exit"). The hook-based clang canary
therefore cannot see a wrapper's own open.

## Decomposition

surfaces: the hook's write path in `tools/` (the `LD_PRELOAD` hook)
guards: an open made before an `exec` is recorded
gap: the write happens at exit only
track: judgement

## Required Fix

Write the process's opens before an `exec` as well as at exit.

## Out of Scope

Other hook writes; the ptrace spine.

## Acceptance Test

A wrapper that opens the fifo then execs a clang canary records the open. Mutation: drop the write before `exec`, and the
open is absent (red).

## Outcome

# UX-2758: a traced sandbox starts with SIGPIPE and SIGXFSZ ignored

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's joint attack on PRs 483 and 485, 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools/native_trace | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names it

## Motivation

`bwrap_shim.py` is Python, which ignores SIGPIPE and SIGXFSZ, and `exec`s the real `bwrap` without restoring them. Every program in
the sandbox inherits both. One recipe with the shim and with `bwrap` alone, on main `5ce8191dc`:

| recipe | with the shim | `bwrap` alone |
|---|---|---|
| `yes \| head -1`, the status of `yes` | 1 | 141 |
| a write past `ulimit -f` | 1 | 153 |

So a step's exit status can differ with and without a capture. Not checked: that an untraced BuildStream starts its sandboxes with both
at their default.

The ignored SIGXFSZ also protects the ptrace spine: at the default, its own log write past the limit ends it, and the step with it.
Restoring the signals in the shim alone would turn a changed status into a lost step.

## Decomposition

surfaces: `tools/native_trace/bwrap_shim.py`, the spine
input classes: SIGPIPE; SIGXFSZ below and past the limit; spine off, on and `auto`
guards: the two recipes above, with and without the shim

## Required Fix

The sandboxed command starts with the two signals as BuildStream left them, and the spine survives its own refused write.

## Out of Scope

The hook's own writes (`UX-3002`).

## Acceptance Test

Both recipes give the same status with and without the shim, spine off and on, and a spine whose log is past `ulimit -f` still lets
the step end with its own status.

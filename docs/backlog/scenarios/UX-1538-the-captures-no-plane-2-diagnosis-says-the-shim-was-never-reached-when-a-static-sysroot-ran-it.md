# UX-1538: the capture's no-plane-2 diagnosis says the shim was never reached when a static sysroot ran it

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the UX-1523 CI investigation | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** none — open; the fixture lands with the fix

## Motivation

The 18-jobserver-leak capture printed `PLANE 2 CAPTURED NOTHING ... the bwrap shim was never reached`. The shim ran: Sandboxes attributed 1 of 1 and the invocation joined. The hook recorded no process inside that sysroot, because its applets are static (busybox-style). The diagnosis is wrong for this shape.

## Decomposition

surfaces: the capture's `PLANE 2 CAPTURED NOTHING` message and the branch that picks its text
guards: a fixture whose shim is attributed and joined, with only static applets in its sysroot, prints no "never reached" text
gap: the message assumes a shim that ran always leaves a hook process in the sysroot
track: bounded; the message names the static-applet case and stops claiming the shim was never reached

## Required Fix

In `tools/bst_native_build_tracer.py`'s no-plane-2 message: when the shim is attributed and joined but no hook process lies in its sysroot, say that the sysroot ran no dynamically hooked process. Do not change the capture's verdict.

## Out of Scope

Making the hook see static applets. The verdict's exit status.

## Acceptance Test

The fixture prints no "never reached" text and names the static-applet case. Mutation: restore the old sentence (red).

## Outcome

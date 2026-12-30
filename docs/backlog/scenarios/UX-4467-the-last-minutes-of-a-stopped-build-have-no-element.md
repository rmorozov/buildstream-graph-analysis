# UX-4467: the elements built in the last minutes of a stopped build are named by their folder

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-4460`'s build of 383 freedesktop-sdk elements, stopped at its time, 2026-12-30 | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

One Ctrl-C at the end cost the names of all that ran beside the elements it cut:

```text
above-libxml2 of round 360, by_element of plane2.json     processes   cpu_us
buildstream-build   (the shared build root's name)        15475       357 s
skopeo              (a source folder's name)               1680       153 s
stopped: spirv-llvm-translator (begun 457 s before the end), udisks, wget2, wpa-supplicant
finished with SUCCESS in those 457 s and in no row: steam-devices, tpm2-pkcs11, upower, usbutils, weston, skopeo's build
```

An element cut by the stop has a FAILURE line, so an end, and a log without its last line. So it is not `settled`, and `correlate_invocations` calls each sandbox that ran inside its span ambiguous, even where the sandbox's commands are in one element's log only. `with_open` (`UX-3427`) settles such a log where the element has no end line, and here it has one.

## Decomposition

surfaces: `ElementLogs.with_open` and `correlate_invocations` in `tools/bst_native_build_tracer.py`
inputs: SIGINT, SIGTERM, a kill; a log cut inside a block; a log lost to a full disk
track: judgement: which logs without a last line still hold all the blocks that were run

## Required Fix

After one Ctrl-C an element that finished keeps its processes. A sandbox that nothing names is not shown as if a folder were an element.

## Out of Scope

A sandbox whose own log is lost. Declined: nothing says whose it was, because the log is the only witness.

## Acceptance Test

A stopped build over a shared build root: each finished element is in `by_element`, and no folder is. Mutation: the cut element unsettled again.

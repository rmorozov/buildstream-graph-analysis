# UX-4466: meson's probe folders are reported as the source subtrees of an element

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-4460`'s build of 389 freedesktop-sdk elements, 2026-12-30 | **Serves:** R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `tracer` · wrong-figure

**Guard:** none — open, no guard named yet

## Motivation

meson compiles its real sources by a relative path and only its probes by a full one, so the probes alone set the root:

```text
$ bga correlate, the-rest of round 360
components/p11-kit.bst ... compiler CPU by source subtree: tmpfj9kb1nk 31 ms (0.1%), tmpcnbw5o8z 30 ms (0.1%), ...; 97.4% unattributed
root: /buildstream-build/_builddir/meson-private    relative: 235 of 238 unkeyed processes
```

`openssl`, `python3`, `gdb` and `linux` are 100% unattributed for the same reason: their makefiles name sources by relative paths, and the working folder is not in the record.

Medium by the group's rule: `tracer` · wrong-figure has no other row above Low since `UX-4440` closed.

## Decomposition

surfaces: `compile_cost_by_subtree` in `tools/bst_native_build_tracer.py`
inputs: meson probes; cmake's `CMakeScratch`; ninja's and make's relative sources
track: judgement: whether the record gains the working folder, or the report only stops naming scratch

## Required Fix

No folder that a build system makes for its probes is named as a source subtree.

## Out of Scope

A split for relative sources, if it needs a new field in the trace. Declined: it is a task of its own, because it costs every process.

## Acceptance Test

A meson element's row names no `tmp*` folder. Mutation: the rule taken out.

# UX-4466: meson's probe folders are reported as the source subtrees of an element

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-4460`'s build of 389 freedesktop-sdk elements, 2026-12-30 | **Serves:** R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `tracer` · wrong-figure

**Guard:** `tests/unit/test_an_elements_compile_cpu_is_split_by_source_subtree.py`

**Raises:** `tools/native_trace/source_subtree.py`: the rule and what it lets through.

## Motivation

meson compiles its real sources by a relative path and only its probes by a full one, so the probes alone set the root:

```text
$ bga correlate, the-rest of round 360
components/p11-kit.bst ... compiler CPU by source subtree: tmpfj9kb1nk 31 ms (0.1%), tmpcnbw5o8z 30 ms (0.1%), ...; 97.4% unattributed
root: /buildstream-build/_builddir/meson-private    relative: 235 of 238 unkeyed processes
```

`openssl`, `python3`, `gdb` and `linux` are 100% unattributed for the same reason: their makefiles name sources by relative paths, and the working folder is not in the record.

## Decomposition

surfaces: `compile_cost_by_subtree` in `tools/bst_native_build_tracer.py`
inputs: meson probes; cmake's `CMakeScratch`; ninja's and make's relative sources
track: judgement: whether the record gains the working folder, or the report only stops naming scratch

## Decision

```text
Route:     a folder that meson, cmake or g-ir-scanner makes for its probes, and all of /tmp, where a `configure` makes its own and BuildStream stages no source, is counted as outside the tree, so it names no subtree
           and moves no root. `CMakeFiles/<target>.dir` stays: a precompiled header is compiled there
Rejected:  the working folder in each record, which would split relative sources too: it costs every process
```

## Required Fix

No folder that a build system makes for its probes is named as a source subtree.

## Out of Scope

A split for relative sources, if it needs a new field in the trace. Declined: it is a task of its own, because it costs every process.

## Acceptance Test

A meson element's row names no `tmp*` folder. Mutation: the rule taken out.

## Outcome (round 367, 2026-12-30)

**The gap**, over the six captures of round 360: 347 of 419 elements with a root name a probe's folder, and 162 name nothing else.

**The gap and the close**, a real meson 1.13.1 project of one source and ten probes, traced by the hook and folded twice:

```text
before  root .../_b/meson-private   tmpb264dbga 11 ms, tmp7w3n44v7 11 ms, tmpv6_jqlp7 10 ms, and seven more
after   root none                   no subtree; 117.7 of 117.7 ms unkeyed, 10 processes of 16 outside the tree
```

**Mutations:** the rule taken out, 7 failed of 26; `CMakeFiles/<target>.dir` dropped with the rest, 1 failed; any `*.dir` in the path kept, 1 failed.

**Deviation:** `tests/fixtures/sandbox_shards/report.json` was written again: its compiles in `/tmp` are now outside the tree. The merge of shards is still guarded (its sum taken out: 10 failed).

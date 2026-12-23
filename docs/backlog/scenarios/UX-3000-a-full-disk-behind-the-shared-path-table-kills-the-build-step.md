# UX-3000: a full disk behind the shared path table kills the build step

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 271's reproduction of `UX-2680`, 2026-12-23, pre-existing since `UX-1241` | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_refused_block_is_said_and_marks_nothing.py`

## Motivation

`map_seen_table` in `tools/native_trace/hook.c` sizes the sandbox's shared table with `ftruncate`, which allocates nothing.
The first path marked in it then faults on a page the disk cannot give, and the kernel sends the traced command SIGBUS.
With `--trace-opens` on, a full capture disk ends a build step that would have passed. Main, `cat dep1`, table on a full tmpfs:

```text
Bus error  LD_PRELOAD=main.so ... BST_TRACE_OPENS_SEEN=full/seen cat dep1        exit 135
```

## Decomposition

surfaces: `map_seen_table` in `tools/native_trace/hook.c`
inputs: a full disk, one with room, a table another process already sized, a file system without `fallocate`
gap: an instrument ends the build it watches

## Decision

`UX-2680`'s, which holds both.

## Required Fix

The table's blocks are allocated before it is mapped; with none to give, the process goes without a table.

## Out of Scope

Where the tracer puts its scratch.

## Acceptance Test

The command above exits 0 and prints its file. A mutation back to `ftruncate` reddens it.

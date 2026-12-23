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

A copy-on-write file system (`UX-3004`). Where the tracer puts its scratch.

## Acceptance Test

The command above exits 0 and prints its file. A mutation back to `ftruncate` reddens it.

## Outcome (round 271, 2026-12-23) — 🟢 Done

### The gap and the close, measured

```text
cat dep1, table on a full tmpfs    main  Bus error, exit 135    here  exit 0, its path logged, no table
```

### Mutations verified red and reverted (2)

| mutation | reddened |
|---|---|
| `ftruncate` for `fallocate` | `test_a_full_disk_under_the_table_ends_no_step`, `test_a_partly_sized_table_is_allocated_before_it_is_used` |
| any size taken for the whole | `test_a_partly_sized_table_is_allocated_before_it_is_used` |

**Deviation:** a file system without `fallocate` gets no table, so its log repeats paths as it did before `UX-1241`.

# UX-3004: a full btrfs under the path table kills the build step

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 271's breaker, 2026-12-23, pre-existing | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

**Invariant:** no store of the hook's can fault.

## Motivation

`UX-3000` allocates the sandbox's shared path table before it maps it. On a copy-on-write file system that covers only a page's
first write: once the page is written back, the next store needs a new block. A 200 MB btrfs loop mount, one process that
fills the table, `sync`, the disk filled, then a process with 400 new paths: SIGBUS, exit 135, in 5 of 5.

## Decision

```text
Route:     The shim gives each sandbox a tmpfs of its own, `--tmpfs <bind>-seen`, and the table is a file in it. The mount point is
           beside the bind: in it bwrap would make a directory on the capture's disk, and end the build on a full one. A
           tmpfs page `fallocate` gave is never copied on write, so no store needs a block. The mount goes with the sandbox: no
           file on the host, and 256 KiB less per sandbox in the capture's scratch. The refused file stays on the
           capture's disk, named by `BST_TRACE_OPENS_REFUSED`, for it is read after the sandbox is gone (UX-3001).
Rejected:  NOCOW (`chattr +C`): btrfs still copies a page after a snapshot, and other file systems copy too. The host's
           /dev/shm: outside the capture's directory, and left behind by a killed shim. A SIGBUS handler: the program's.
           No table on such disks: the log grows 5 times (`UX-1241`).
Proof:     the btrfs case exits 0 in 5 of 5; a real build's log is as large as with the table on ext4.
```

## Decomposition

surfaces: `allocate`, `map_seen_table` in `tools/native_trace/hook.c`; where `tools/native_trace/bwrap_shim.py` puts the table
inputs: btrfs, with and without NOCOW; tmpfs; ext4; a kernel whose btrfs reserves a block for a NOCOW page too
gap: an instrument ends the build it watches

## Required Fix

No store into the table can fault on a disk with no room, on any file system the capture runs on. No table on these costs each
path being logged once per process again (`UX-1241`: 10.6 MB against 1.9 MB), so where the table lives is the decision to make.

## Out of Scope

The log's own refused writes (`UX-2680`).

## Acceptance Test

The btrfs case above exits 0 in 5 of 5. A mutation back to a mapped file on the capture's disk reddens it.

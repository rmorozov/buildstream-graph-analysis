# UX-3004: a full btrfs under the path table kills the build step

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 271's breaker, 2026-12-23, pre-existing | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_sandbox_writes_a_path_once.py`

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

## Attacks

Breaker design pass, round 274 (opus, 2026-12-23). "A:" is the answer.

1. High · capacity · new · A mount point inside the bind is a directory on the full disk: bwrap refuses 10 of 10 sandboxes. A: it is
   beside the bind, in the sandbox's own `/tmp`.
2. Low · capacity · new · The tmpfs is charged to the memory cgroup: at a limit with 128 KiB left, 2 of 4 runs died. A: residual.
3. Suspect · unrun-mode · A sandbox whose `/tmp` is read-only refuses the mount. A: BuildStream's is a tmpfs.

## Outcome (round 274, 2026-12-23) — 🟢 Done

**Premise:** held, in a narrower case than the Motivation's: the disk must still take the log's next block and not the table's pages.
With 0 bytes free the block is refused, and since `UX-2680` a refused block stores nothing in the table.

### The gap and the close, measured

```text
                                              main                  here
example 06's log, 3 and 2 runs, bytes         1,396,885-1,397,420   1,393,834-1,396,719
files left in the capture's scratch           a table a sandbox     none
```

One real bwrap sandbox by the shim, its bind a 200 MB btrfs on a loop device (`truncate`, `mkfs.btrfs`, `mount -o loop`): a first
`cat` puts 3,000 paths in the table, the disk is synced and filled to 64 KiB free, a second `cat` opens 400 new paths. The paths do
not exist, so `cat` alone exits 1. As root, five runs each, `cfd1b1e12` being main without this row:

```text
$ python3 docs/audits/data/round-274-full-btrfs/full_btrfs.py <checkout of cfd1b1e12> <new directory>
64 KiB free
the step's second cat: exit 135
table on btrfs
sandbox exit 0
$ python3 docs/audits/data/round-274-full-btrfs/full_btrfs.py . <new directory>
64 KiB free
the step's second cat: exit 1
table on tmpfs
sandbox exit 0
```

All five of each printed the same.

### Mutations verified red and reverted (1)

| mutation | reddened |
|---|---|
| the table back in the bind | both cells of `test_a_sandbox_writes_a_path_once.py` that name the tmpfs |

**Deviation:** the guard says where the table lives, in the shim's argv and in a real bwrap sandbox, not that a full btrfs ends
nothing: that needs root, a loop mount and `mkfs.btrfs`, and was run by hand, by the script above.

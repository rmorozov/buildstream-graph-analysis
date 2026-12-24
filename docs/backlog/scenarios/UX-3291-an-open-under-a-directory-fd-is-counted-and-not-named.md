# UX-3291: an open under a directory fd is counted and not named, so a read of a library through one goes unsaid

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** round 291, the breaker's build pass on UX-1802 | **Serves:** R3, R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`record_openat` counts a relative open under a directory fd and records no path (`UX-865`). `UX-1802` withholds `interface_only` when a
directory above the library was opened by a name it knows; `opendir` is not recorded, and a link of another name is not known:

```text
$ od /usr/lib libfoo.so          (opendir, then openat(dirfd(d), "libfoo.so")): interface_only true, dirfd=1
$ tar -C lib_alias libfoo.so     (lib_alias -> lib): interface_only true, dirfd=1
```

In the first 4,000,000 bytes of the `captures/fdsdk-cold-latest` raw log, 4 of 8 sandboxes hold such opens, 86 in all, so refusing every element
with one would refuse half.

## Decision

Route:     a relative open under a directory fd is joined to `readlinkat("/proc/thread-self/fd/N")`, by the code and the guard `UX-3011` gave the cwd's `getcwd`; it adds to `relative`, and to `dirfd` where no name is had
Rejected:  remembering what each directory fd was opened as: `opendir`, `dup`, a fork and a passed fd all miss the table
Rejected:  counting a failure in `dropped`: one deleted directory would refuse the whole element
Files:     tools/native_trace/hook.c, tests/unit/test_an_open_under_a_directory_fd_is_named.py, and the two tests that held the count
Size:      about 30 lines
Guard:     `open`, `opendir`, a link and `..`; a deleted directory, a refused and a trapped call, a thread with its own table
Mutation:  the fd ignored; `self` for `thread-self`; ` (deleted)` kept; the handler's answer believed
Class:     product
Invariant: a name is recorded only as the kernel gave it; what has none is counted, once
Proof:     "is this the directory of the open": the kernel's name of the very descriptor, asked before the call; another thread's `dup2` or rename between the two is the one thing that changes it
Residual:  a descriptor from outside the root (a chroot's, a detached mount's) is named from its own root; `readlinkat` is a call at an open where there was none, named by `bga doctor`

## Attacks

Breaker design pass (opus, 2026-12-24) on a prototype, with both other rows of the round, **new Highs: 1**. None here; "A:" is the answer.

1. Medium · identity · new · A directory on a mount that `umount2(MNT_DETACH)` or `open_tree` took off the tree reads as a path from that mount's root, with no mark. A: a residual: it takes `CAP_SYS_ADMIN`, and telling it apart takes two more calls at each such open.
2. Low · identity · new · A name under a regular file's descriptor fails with ENOTDIR and is recorded. A: as an open of a name that is not there is, on main.
3. Low · scale · new · The log grows by some 120 bytes for each directory `rm -r` walks, so a `ulimit -f` cuts it sooner. A: the paths are the point; the cut is said.
4. A handler that jumps out of the trapped `readlinkat` loses the opens it jumped over. A: the new call, which `bga doctor` names.

An open under a directory fd takes about 1 µs more: `tar -x` of 20,000 files 135 to 158 ms (least of 8), `rm -r` of 30,000 names 498 to 538 ms.

## Decomposition

Surfaces: `record_openat`, `read_cwd` and `record_joined` in `tools/native_trace/hook.c`; the `dirfd=` count. Input classes: a directory fd of `open`, of `opendir`, a link, a deleted directory, a filter that refuses `readlink`.

## Required Fix

Join the path under the directory's own name, read from `/proc/self/fd`, as a relative open is joined under the cwd; count it only where that fails.

## Out of Scope

`opendir` itself, and a directory read with no open under it.

## Acceptance Test

Both commands above read `other` and not interface-only; a filter that kills the new call is named by `bga doctor`; a deleted directory is counted, not joined.

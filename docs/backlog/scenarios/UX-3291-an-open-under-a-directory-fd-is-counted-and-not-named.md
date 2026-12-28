# UX-3291: an open under a directory fd is counted and not named, so a read of a library through one goes unsaid

**Priority:** Medium | **Status:** 🟢 Done | **Found by:** round 291, the breaker's build pass on UX-1802 | **Serves:** R3, R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_an_open_under_a_directory_fd_is_named.py`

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

Route:     a relative open under a directory fd is joined to `readlinkat("/proc/thread-self/fd/N")`, by `UX-3011`'s join; it adds to `relative`, and to `dirfd` where no name is had, below a call of the hook's own, or where SIGSYS is blocked
Rejected:  remembering what each directory fd was opened as: `opendir`, `dup`, a fork and a passed fd all miss the table
Rejected:  naming a directory opened there too: a `find` over the staged tree opens each directory and would make every dependency a used one (the verifier's)
Rejected:  counting a failure in `dropped`: one deleted directory would refuse the whole element
Files:     tools/native_trace/hook.c, tests/unit/test_an_open_under_a_directory_fd_is_named.py, and the two tests that held the count
Size:      about 30 lines
Guard:     `open`, `opendir`, a link and `..`; a deleted directory, a refused and a trapped call, a thread with its own table
Mutation:  the fd ignored; `self` for `thread-self`; ` (deleted)` kept; the handler's answer believed
Class:     product
Invariant: a name is recorded only as the kernel gave it; what has none is counted, once
Proof:     "is this the directory of the open": the kernel's name of the very descriptor, asked before the call; another thread's `dup2` or rename between the two is the one thing that changes it
Residual:  a filter that traps `rt_sigprocmask` ends a program that opens under a descriptor with SIGSYS blocked (Attack 10); a descriptor from outside the root (a chroot's, a detached mount's) is named from its own root; `readlinkat` is a call at an open where there was none, named by `bga doctor`

## Attacks

Breaker design pass (opus, 2026-12-24) on a prototype, with both other rows of the round, **new Highs: 1**. None here; "A:" is the answer.

1. Medium · identity · new · A directory on a mount that `umount2(MNT_DETACH)` or `open_tree` took off the tree reads as a path from that mount's root, with no mark. A: a residual: it takes `CAP_SYS_ADMIN`, and telling it apart takes two more calls at each such open.
2. Low · identity · new · A name under a regular file's descriptor fails with ENOTDIR and is recorded. A: as an open of a name that is not there is, on main.
3. Low · scale · new · The log grows by some 120 bytes for each directory `rm -r` walks, so a `ulimit -f` cuts it sooner. A: a walk's directories are only counted now; the cut is said.
4. A handler that jumps out of the trapped `readlinkat` loses the opens it jumped over. A: the new call, which `bga doctor` names.

Second pass, on the built code (opus): none High.

5. Medium · signal · new · A filter that traps `readlinkat` and `rt_sigprocmask`, with a handler that opens under a descriptor: 159, or 139 with SA_NODEFER, for 0. A: below its own call the hook asks nothing for such an open, and elsewhere it asks the mask first: 8 of 8 shapes as on main. Under `getcwd` it is main's own fault.
6. Low · capacity · new · A name with no end before an unmapped page gives 139 for EFAULT, as an open under the cwd does on main.

Third pass, on the answer (opus): none High.

7. Medium · signal · new · The mask's question, trapped, with a handler that opens under the cwd: 159 or 139 for 0 in 12 of 12 modes, none on main. A: the cwd's code is main's again and the descriptor's has a word of its own; 32 of 32 as on main.
8. Low · signal · new · After a jump out of the hook's call, the thread's later opens under a descriptor from deeper frames are counted, not named. A: accepted; the count is true.

Fourth pass, on that answer (opus), 2,592 cases: none High.

9. Medium · signal · new · `readlinkat` and `getcwd` both trapped, with a handler that opens under the cwd: 159 for 0. A: below the link's own read a cwd open asks the mask first, which no filter traps there.
10. Medium · signal · new · `rt_sigprocmask` trapped, and SIGSYS blocked already as the open is made, by the program's own trap or a jump out of one: the mask's question ends it, 159 for 0. A: a residual: no call tells it, the trap set is one no program is known to have, and `bga doctor` names the call. Two processes on one storage meet it too.

An open under a directory fd takes about 1 µs more: `tar -x` of 20,000 files 146 to 174 ms (least of 8), `rm -r` of 30,000 names was 498 to 538 ms, and asks nothing now.

## Decomposition

Surfaces: `record_openat`, `read_cwd` and `record_joined` in `tools/native_trace/hook.c`; the `dirfd=` count. Input classes: a directory fd of `open`, of `opendir`, a link, a deleted directory, a filter that refuses `readlink`.

## Required Fix

Join the path under the directory's own name, read from `/proc/self/fd`, as a relative open is joined under the cwd; count it only where that fails.

## Out of Scope

`opendir` itself, and a directory read with no open under it.

## Acceptance Test

Both commands above read `other` and not interface-only; a filter that kills the new call is named by `bga doctor`; a deleted directory is counted, not joined.

## Outcome

**The gap, measured.** `tar -C alias libfoo.so` under main's hook at `c46febe79` ends with `dirfd=1` and no path of the library. **The close**: the
same command names `lib/libfoo.so` by its directory's real name, with `dirfd=0`, and so do `opendir`, a duplicate, and `..`.

```text
tar -x of 20,000 files (8 runs)    no hook   main   this
least, ms                          145       146    174
median, ms                         148       152    177
```

A deleted directory, one whose name does not fit, and a refused `readlinkat` are counted in `dirfd` as before, and refuse nothing more.

### Mutations verified red and reverted (12)

| mutation | failed |
|---|---|
| the descriptor ignored, the cwd in its place | 12 |
| `/proc/self/fd` for `/proc/thread-self/fd` | 1 |
| ` (deleted)` kept as a name | 1 |
| what a trap's handler answered believed | 3 |
| a failure counted in `dropped` | 9 |
| no guard against a handler that opens there too, by the descriptor; by the cwd | 3; 2 |
| asked in a block; asked with no mask read | 1; 3 |
| one word for the cwd and the descriptor; a cwd open below the link's read asks no mask | 6; 1 |
| a walk's directory named; a pipe's link joined | 1; 4 |

### Deviation from the Required Fix

Six tests had counted a real directory's descriptor: two now hold the name, and four, about counters that outlive an exec, a fork or a refused block,
open under -1, which names no directory. A capture taken before this keeps its count; nothing is read back into it.

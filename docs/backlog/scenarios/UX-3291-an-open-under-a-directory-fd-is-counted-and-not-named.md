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

## Decomposition

Surfaces: `record_openat`, `read_cwd` and `record_joined` in `tools/native_trace/hook.c`; the `dirfd=` count. Input classes: a directory fd of `open`, of `opendir`, a link, a deleted directory, a filter that refuses `readlink`.

## Required Fix

Join the path under the directory's own name, read from `/proc/self/fd`, as a relative open is joined under the cwd; count it only where that fails.

## Out of Scope

`opendir` itself, and a directory read with no open under it.

## Acceptance Test

Both commands above read `other` and not interface-only; a filter that kills the new call is named by `bga doctor`; a deleted directory is counted, not joined.

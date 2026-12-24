# UX-3290: the hook misses every file read through stdio, so a linked library reads as never opened

**Priority:** High | **Status:** 🟢 Done | **Found by:** round 291, the breaker's design pass on UX-1802 | **Serves:** R3, R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_file_read_through_stdio_is_recorded.py`

## Motivation

`tools/native_trace/hook.c` interposes `open*` alone. glibc's `fopen` and `freopen` reach the kernel without the PLT, and so do the
fortified `__open_2` names a `-D_FORTIFY_SOURCE` program calls. GNU ld reads its inputs with `fopen`; only gcc's LTO
plugin opens them again with `open`. C++ streams, cmake, ninja and pkg-config read through `fopen` too. A dependency
read only that way is a false "never read", the one failure `compute_declared_vs_used` is written against.

```text
link                                     library recorded
gcc main.c -lfoo                         yes (the LTO plugin's own open)
gcc -fno-use-linker-plugin main.c -lfoo  no
clang main.c -lfoo                       no
pkg-config --cflags foo                  foo.pc: no
```

An absolute path spelled through `..`, as gcc spells its own library directory, is recorded and then matches nothing:
`/usr/lib/gcc/x86_64-linux-gnu/13/../../../x86_64-linux-gnu/libc.so`.

## Decomposition

Surfaces: the hook's interposed names; the opens reader's path table. Input classes: `fopen`, `fopen64`, `freopen`, a C++ stream, the four
fortified opens with and without a directory fd, a real link without the plugin, `..`, `.`, `//` in an absolute path.

## Required Fix

Record the path of each of those calls as `open`'s is, then forward to glibc's own. Collapse an absolute path as the hook collapses a
relative one, in the reader, so a stored log reads right too. Resolve every wrapped name before the program runs.

## Out of Scope

The dynamic loader's opens, `dlopen`, `stat` and `access`, locale files `setlocale` opens inside glibc, and a symlinked alias of a directory.

## Acceptance Test

One program calls each name on its own file and every file is recorded; a real link without the LTO plugin records its library, and
`compute_declared_vs_used` calls that dependency used. Dropping any one wrapper reddens its case.

## Outcome

**The gap, measured.** The table above, from the breaker's logs of the hook at `b52d00810` (Ubuntu 24.04, gcc 13.3.0, binutils 2.42).

**The close, measured.** The same four commands with this hook, one library with a header, a `.so` and a `.pc`:

```text
pkg-config --cflags foo                  foo.pc
clang main.c -lfoo                       foo.h libfoo.so
gcc -fno-lto main.c -lfoo                foo.h libfoo.so
gcc -fno-use-linker-plugin main.c -lfoo  foo.h libfoo.so
```

Eight names are wrapped by one macro, each forwarding to glibc's own; a missing one leaves `ENOSYS`, as `open`'s wrapper does. Stored logs
gain the collapse and cannot gain the opens.

The breaker's pass over the first build found that a wrapper's first call asked `dlsym`, which takes the loader's lock: a library whose
constructor waits for a thread that opens a file hung in `dlopen`, with `--trace-opens` off too, and a pending `dlerror` was cleared. `open` did
both on main. The constructor resolves all twelve names now, before the program has a thread:

```text
$ LD_PRELOAD=hook.so BST_TRACE_LOG=x timeout 5 ./host ./plugin.so   (its thread calls fopen; open)
main b52d00810      loaded, rc 0; hung, rc 124
first build         hung, rc 124; hung, rc 124
this                loaded, rc 0; loaded, rc 0
```

A wrapper calls glibc's function first and records after it, but not a path that failed with `EFAULT`: reading that one ended the
program, as `open`'s wrapper does on main.

### Mutations verified red and reverted (20)

| # | mutation | failed |
|---|---|---|
| M1..M8 | one wrapper removed: `fopen`, `fopen64`, `freopen`, `freopen64`, `__open_2`, `__open64_2`, `__openat_2`, `__openat64_2` | 1, 2, 1, 1, 1, 1, 1, 1 |
| M9 | the directory fd ignored | 1 |
| M10 | no collapse | 2 |
| M11, M12 | two leading slashes kept, as `normpath` keeps them; a trailing one | 1; 1 |
| M13..M15 | nothing resolved in the constructor; not `open`; not `fopen` | 2; 2; 2 |
| M16..M18 | a fork child's window not placed; `errno` cleared; `__openat64_2`'s directory fd ignored | 1; 1; 1 |
| M19, M20 | a path the kernel refused as unreadable recorded; `errno` not put back after the record | 1; 1 |

### Deviation from the Required Fix

`test_jsgates_fortified_open_is_glibcs_own.py` held `unique=1` for a fortified open, the gap itself; it holds 2 now.

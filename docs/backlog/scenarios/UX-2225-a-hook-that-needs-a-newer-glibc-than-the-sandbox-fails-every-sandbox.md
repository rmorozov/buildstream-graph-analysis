# UX-2225: a hook that needs a newer glibc than the sandbox fails every sandbox

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-2018 | **Found by:** Ruslan, `bga snapshot --trace-opens --trace-spine=on --jobserver=auto --diagnose --bst-patch jobserver` from a cross-built prebuilt wheel, 2026-12-16 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** test_a_prebuilt_preload_links_no_libc.py

## Motivation

Every sandbox died with `sh: /lib/x86_64-linux-gnu/libc.so.6: version 'GLIBC_2.38' not found (required by
/tmp/.bst-native-trace/hook.so)`. The stamp read `glibc: 2.43`, the build host's, while the wheel was cross-built
against a 2.24 sysroot: `builder_glibc()` reads the host, not the names the preloads need. Measured three more holes on
the way: hook.c's `strtol`/`strtoll`/`strtoull` bind `__isoc23_*` (glibc 2.38) under any glibc >= 2.38 headers, so a
neutral wheel built on Ubuntu 24.04 fails on 2.35 with `undefined symbol: __isoc23_strtol`; `find()` trusts any
`hook.so` beside a stamp that matches `hook.c`; and a hook compiled at capture states no glibc floor at all.

## Decomposition

surfaces: `prebuilt.py`'s stamp and `find()`, hook.c's number parsing, the capture's hook line
guards: input classes - a name every glibc has, a C23 name, no libc.so.6 (headers), a swapped neutral hook, a linked
hook with its digest stamped, a compiled linked hook; extends the installed-capture journey (UX-1373)
gap: the floor is read from the host
track: bounded: one module, one test file

## Required Fix

The stamp's `glibc` is the newest first version, in the compiler's own libc, of the names the preloads need, never
below 2.17 (manylinux2014, the CI load matrix's floor); the compiler's headers decide when it has no libc.so.6.
hook.c binds plain `strtol`/`strtoll`/`strtoull` under glibc. The stamp records each binary's sha256 and `find()`
refuses a swapped binary and any preload that names a library or a symbol version. A capture that compiles its hook
prints the glibc that hook needs.

## Out of Scope

`stat`/`fstat` bind `GLIBC_2.33` under glibc >= 2.33 headers; the stamp now says so, the hook still needs it.
Probing the sandbox's own libc before the build.

## Acceptance Test

A floor is read from the names and never from `confstr`; a C23 name raises it to 2.38; the shipped hook names no
`__isoc23_*`; a swapped neutral hook and a linked hook with its digest stamped are refused; a compiled hook names
its newest `GLIBC_` version (container).

## Outcome (round 224, 2026-12-16) — 🟢 Done

**Premise:** held — the error text is a hook linked against glibc >= 2.38, and the stamp's floor is the host's.

### The gap, measured

```text
$ BGA_HOOK=prebuilt pip wheel --no-deps .            # Ubuntu 24.04, glibc 2.39, main 65d6a4734
bga-0.8.0-py3-none-manylinux_2_39_x86_64.whl          # stamp glibc 2.39, musl_lacks __isoc23_strto{l,ll,ull}
# chroot of Ubuntu 22.04's libc6 2.35-0ubuntu3 plus dash:
$ LD_PRELOAD="/tmp/.bst-native-trace/hook.so libdl.so.2" /bin/sh -c true    # that wheel's neutral hook
/bin/sh: symbol lookup error: /tmp/.bst-native-trace/hook.so: undefined symbol: __isoc23_strtol
$ cc -shared -fPIC -O2 -o hook.so hook.c -ldl; LD_PRELOAD=/tmp/.bst-native-trace/hook.so /bin/sh -c true
/bin/sh: /lib/x86_64-linux-gnu/libc.so.6: version `GLIBC_2.38' not found (required by /tmp/.bst-native-trace/hook.so)
```

The second line is Ruslan's text byte for byte, and only a hook linked against libc (a capture-time compile, or a
pre-0.7.1 prebuilt) can produce it: the neutral build names no version, so it fails on the symbol instead.

### After

```text
$ python3 -c "prebuilt.build(out, ['cc'])"            # same host
stamp glibc 2.33, musl 1.1, musl_lacks []             # newest first version: stat/fstat GLIBC_2.33
$ LD_PRELOAD="/tmp/.bst-native-trace/hook.so libdl.so.2" /bin/sh -c "echo ok"   # same 2.35 chroot
ok                                                    # and a START row in BST_TRACE_LOG
```

The floor moves from the host's 2.39 to the names' 2.33, and from 2.43 to 2.17 for a 2.24 sysroot; the hook loads
on 2.35 where it failed.

### Mutations verified red and reverted (5)

| # | mutation | reddened |
|---|---|---|
| A1 | hook.c's `#ifdef __GLIBC__` redirect off | `test_the_real_preloads_link_only_names_musl_1_1_exports`, `test_the_shipped_hook_reads_numbers_without_the_c23_names`, 2 |
| A2 | `glibc_floor` reads `confstr` | `test_names_every_glibc_has_stamp_the_floor`, `test_the_build_hosts_own_glibc_is_not_read`, `test_a_c23_name_raises_it_to_2_38`, 3 |
| A3 | `find()` skips the binary digest | `test_a_swapped_neutral_hook_is_refused`, 1 |
| A4 | `find()` skips `preload_links` | `test_a_linked_hook_is_refused_even_with_its_digest_stamped`, 1 |
| A5 | `needs_glibc` returns None | `test_a_linked_hook_names_its_newest_version_and_a_neutral_one_none`, 1 |

A3's first guard swapped in a linked hook, which A4's check also refused: green under A3, rewritten to a neutral one.

### Deviation

Which path staged a linked hook in Ruslan's run is not settled here: every staging site in the tree copies
`find()`'s file, so the leading reading is a `bga` on PATH older than 0.7.1. The capture's print now names the hook's
path and, for a compiled one, its glibc floor. The capture-time line is unguarded.

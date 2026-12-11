# UX-2018: a prebuilt hook loads in any sandbox, on x86_64 and aarch64

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan on the backlog overview thread, 2026-12-11 (cibuildwheel for relocatable prebuilt hooks, "or propose better way") | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_prebuilt_preload_links_no_libc.py; the load matrix is CI's `prebuilt-portable`

## Motivation

The prebuilt wheel (`UX-1373`, `UX-1521`, `UX-1525`) is built by hand-rolled `docker run` steps in
`ci.yml` (`prebuilt-portable`), for x86_64 only: manylinux2014 (glibc 2.17) and Alpine (musl 1.2). Two gaps:

- **The tag answers the wrong host.** pip picks the wheel by the host's libc, but `hook.so` and `jsgate.so` are
  `LD_PRELOAD`ed into the BuildStream *sandbox*, whose libc is the runtime's. A musl host building a glibc
  runtime (or the reverse) installs a hook that fails to load (`exit 127` on musl for a glibc hook, ci.yml:1185).
  `spine` and `bga-token` are already `-static`, so only the two preloads are tied to a libc.
- **No aarch64 wheel**, though Graviton is the one 16-core host bga has read.

A libc-neutral preload, measured on main `a9a73860` (glibc 2.39 host):

```text
gcc -shared -fPIC -O2 -o hook_std.so hook.c -ldl            NEEDED libc.so.6, ld-linux;  GLIBC_2.2.5 .. GLIBC_2.38
gcc -shared -fPIC -O2 -nostdlib -o hook_nolibc.so hook.c -lgcc   no NEEDED, no symbol versions
LD_PRELOAD=hook_*.so sh -c 'cat /etc/hostname'   both rc 0, 2 START rows each
```

Then on GitHub runners, three runs of `probes/hook-libc/probe.sh` in `bst-perf-tools/bga-bench` (branch
`claude/project-thread-g031tw`; runs 48746118130, 48746982529, 48747872184; x86_64 native, arm64 under QEMU). Each
cell `LD_PRELOAD`s one variant into a container running `sh -c 'cat ...; ls /'` and counts the hook's rows:

```text
variant (built in)                    musl 1.1/1.2   glibc 2.17  2.28  2.31  2.35  2.39
std, manylinux2014 (today's prebuilt)  127            ok          ok    ok    ok    ok
std, musl (today's musllinux)          ok             127         127   127   127   127
std, ubuntu 24.04                      127            127         127   127   127   ok    (GLIBC_2.34+)
nolibc, ubuntu 24.04 headers           127            127         127   127   127   ok    (__isoc23_strtol)
nolibc, musl headers                   ok             127         127   127   ok    ok    (fstat < 2.33)
nolibc, manylinux2014                  ok             dlsym       dlsym dlsym ok    ok
nolibc, manylinux2014, preload
  "libdl.so.2 hook.so"                 ok             ok          ok    ok    ok    ok    (START 3, END 2 or 3)
```

arm64 is the same, except that the nolibc manylinux2014 build needs `-mno-outline-atomics`: aarch64 libgcc's
outline atomics call `__getauxval`, which musl does not export (rc 127 without the flag, ok with it). musl skips a
missing `libdl.so.2` in `LD_PRELOAD` silently, and every glibc has one, so one preload list serves all seven. The
probe ran trivial processes only: threads, fork, vfork and the repository's own hook guards were not run under it.

## Decomposition

surfaces: `tools/native_trace/prebuilt.py` (the build commands and the stamp), `setup.py` (the tag),
`.github/workflows/ci.yml` (`prebuilt-portable`, a release job), `docs/guides/real-project.md`
guards: the preload loading and recording START/END in glibc 2.17, 2.28, 2.31 and current, and musl 1.2, on x86_64
and aarch64; the wheel tags
gap: one preload per libc, chosen by the host, and one architecture
track: judgement — two routes, measured before choosing:

- **A. cibuildwheel**: manylinux and musllinux builds per architecture (aarch64 on native arm runners or QEMU),
  `auditwheel` repair, and the existing load tests as `test-command`. Replaces the hand-rolled steps; the
  host-versus-sandbox libc gap stays.
- **B. a libc-neutral preload** (`-nostdlib`, no `NEEDED`, unversioned symbols), so one `hook.so` per
  architecture loads under glibc and musl alike; the wheel becomes `py3-none-linux_<arch>` with a sandbox-libc
  floor rather than a host tag. B still needs a per-architecture build, which A provides: they compose.

## Decision

```text
Route:     B with A's containers, no cibuildwheel. prebuilt.build() links hook.so and jsgate.so -nostdlib -lgcc,
           -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0, -Wl,-z,now, -mno-outline-atomics on aarch64, and refuses a preload
           with any DT_NEEDED or version need. Stamp: libc "neutral", glibc = the build host's (its headers are the
           floor), musl "1.1" only while every strong undefined .dynsym name is in prebuilt.MUSL_SYMBOLS (read from
           Alpine 3.12's and 3.20's ld-musl exports). Tag: manylinux_2_<glibc>_<arch>[.musllinux_1_1_<arch>]. A musl
           build host is refused. find() takes only a neutral stamp, and on a musl host only one with a musl floor.
           Refuses a name glibc binds to a hidden compat version (the oldest, as an unversioned reference does)
           unless judged in COMPAT_SAFE. The capture preloads "hook.so libdl.so.2" when the hook is the prebuilt
           one (musl reads libdl.so.2 as its libc; first, it binds every call ahead of the hook); source mode is
           unchanged. jsgate's realpath takes a buffer (x86_64's realpath@GLIBC_2.2.5 refuses NULL).
           CI's prebuilt-portable becomes an x86_64 + aarch64 (ubuntu-24.04-arm, native) matrix: manylinux2014 build,
           the wheel name asserted, fork+exec rows and an interposed open() on Alpine 3.12/3.20, CentOS 7, Alma 8,
           Ubuntu 20.04/24.04, exec
           from four threads on python:3.12-alpine, CentOS 7 and python:3.12-slim, the wheel installed on Alpine.
Rejected:  cibuildwheel: its two jobs are per-Python builds (the wheel is py3-none) and auditwheel repair (the
           preloads need no library to graft), so it would run with both off around the same docker run; a
           linux_<arch> tag (PyPI refuses it, pip installs it on any libc); one wheel per libc (the tag answers the
           host, the hook loads in the sandbox); source mode neutral too (host headers set the floor anyway).
Files:     tools/native_trace/prebuilt.py; tools/bst_native_build_tracer.py; tools/jobserver/client/jsgate.c (one
           line); setup.py; .github/workflows/ci.yml;
           docs/guides/real-project.md; docs/guides/cli.md; tests/unit/test_a_prebuilt_preload_links_no_libc.py
           (renamed from ..._is_tagged_by_its_hooks_glibc.py); tests/unit/test_a_musl_hook_is_tagged_musllinux.py
           (removed); two stamp fixtures gain libc "neutral"
Size:      350
Guard:     tests/unit/test_a_prebuilt_preload_links_no_libc.py: the real preloads have no NEEDED, no verneed and
           bind now; a libc-linked preload, an unjudged compat binding and a musl build host are refused; the hook
           loads ahead of libdl.so.2; one name outside MUSL_SYMBOLS drops
           the musl floor; the tag names both libcs; find() by stamp and host; exec from four threads and a fork
           record START and END under the neutral hook. CI's wheel name and load matrix on both architectures.
Mutation:  drop -nostdlib; accept any undefined set; drop -z now; ignore neutral in preload(); libdl.so.2 first;
           drop the compat refusal; drop the musl-host clause in find() (each red)
Class:     product (R4)
Invariant: the hook's own code is unchanged; only its link changes, so every row it writes is the same row
Proof:     a preload links no libc (refused at build), binds every name at load (-z now) and to no unjudged compat
           version, and its wheel names a libc only after that libc's exports cover its names (MUSL_SYMBOLS) or its
           headers set the floor (glibc); CI loads it under each and reads an interposed open(), not only exec rows
```

## Attacks

Breaker pass brk2018 (one cheap pass on the Decision and the built head together; Alpine 3.12/3.20, CentOS 7,
Ubuntu 24.04, -nostdlib probes built with the lane's flags). new Highs: 1.

1. High · `LD_PRELOAD="libdl.so.2 hook.so"` on musl 1.1 and 1.2: `cat` writes no OPENS row, a wrapped `open()` is
   never called and `dlsym(RTLD_NEXT, "getpid")` is NULL; START/END still written, so CI's rows passed · musl
   resolves `libdl.so.2` to libc itself, ahead of the hook. Answered: `hook.so libdl.so.2`; CI reads `/etc/hostname`
   among the opens on every image (measured: 1 row on Alpine 3.12, 3.20 and Ubuntu 24.04).
2. Medium · x86_64 glibc 2.17 and 2.39: an unversioned `realpath` binds `realpath@GLIBC_2.2.5`, so jsgate's
   `realpath(token, NULL)` is EINVAL and falls back to the relative path · answered: a buffer, and the build
   refuses any compat binding not judged in `COMPAT_SAFE` (`compat_bound` reads libc's versym: realpath, memcpy,
   clock_gettime, dlsym on 2.39, matching the breaker's list).
3. Medium · a neutral preload loaded without libdl.so.2 on glibc 2.17 exits 127 (`undefined symbol: dlsym`) ·
   `prebuilt.preload()` is the one writer; UX-1856 (which preloads jsgate.so) must take its value from it.
4. Inputs for the guard: secure mode (setuid) with a non-slash name; a clang or sysroot `$CC` whose headers are not
   the host's (the stamp reads the host's glibc); 32-bit ELF in `undefined_symbols`; a process that clears
   LD_PRELOAD. Not run.

## Required Fix

Route B, built with A's tooling, unless the hook guards red under it: `hook.so` and `jsgate.so` built `-nostdlib`
against manylinux2014's glibc 2.17 headers (`-mno-outline-atomics` on aarch64), one per architecture, preloaded as
`libdl.so.2 <hook>` by the shim. The wheel tag stops naming the host's libc. cibuildwheel (or the same containers)
builds x86_64 and aarch64 in CI and attaches the wheels to a release; `prebuilt-portable` becomes its load matrix.

## Out of Scope

Publishing to PyPI (a release-policy call for the owner). Static or `env -i` processes that load no preload.

## Acceptance Test

CI builds the prebuilt wheels for x86_64 and aarch64, and on each architecture the preloads from one wheel record
START and END in an Alpine 3.20 (musl) and a glibc 2.17 container, plus the current Ubuntu. Mutation: link the hook
against libc again (route B) or drop the musl leg from the build matrix (route A), and the musl load test reds.

## Outcome

The close, on this container (glibc 2.39, gcc 13.3.0), `prebuilt.build('/tmp/pb', ['gcc'])`:

```text
stamp   libc neutral  glibc 2.39  musl None      tag manylinux_2_39_x86_64
hook.so  NEEDED none, verneed none, BIND_NOW;   outside MUSL_SYMBOLS: __isoc23_strtol __isoc23_strtoll __isoc23_strtoull
jsgate.so NEEDED none, verneed none, BIND_NOW;  outside MUSL_SYMBOLS: none
```

So a build on new headers is glibc-only by itself; the musl floor is earned in manylinux2014 (CI asserts the name).
`MUSL_SYMBOLS`' 64 names are all exported by Alpine 3.12's (1,697 names) and 3.20's (1,647) `ld-musl-x86_64.so.1`.

The repository's own hook guards under the neutral link: a `cc` on `PATH` that rewrites every `-shared` build of
`hook.c`/`jsgate.c` to `-nostdlib -D_FORTIFY_SOURCE=0 -Wl,-z,now ... -lgcc` (86 builds rewritten), over the 57
`tests/unit` files that compile or load the hook (threads, fork, exec, opens windows, sharers, exit):

```text
1344 passed, 28 skipped in 401.58s     (-n 4; test_the_hook_builds_clean_and_sanitized.py excluded: -nostdlib
                                         drops libubsan's runtime, so its sanitized hook is not the shipped link)
```

Mutations on `tests/unit/test_a_prebuilt_preload_links_no_libc.py` (18 guards):

| mutation | result |
|---|---|
| drop `-nostdlib` | 11 failed |
| accept any undefined set as musl's | 1 failed |
| drop `-Wl,-z,now` | 1 failed |
| `preload()` ignores neutral | 1 failed |
| `find()` drops the musl-host clause | 1 failed |
| the compat binding is not refused | 1 failed |
| `preload()` puts libdl.so.2 first (brk2018's High) | 1 failed |

CI's musl legs, checked here with brk2018's `hook.so` (its `__isoc23_*` renamed) before the push: `/etc/hostname`
opened through the hook once on Alpine 3.12, Alpine 3.20 and Ubuntu 24.04, and 4 START + 4 END for `true` from four
threads on python:3.12-alpine3.20.

CI, PR #411 at `f3f63988` (run 48777880173, `prebuilt-portable`), both architectures green:

```text
wheel   bga-0.7.0-py3-none-manylinux_2_17_<arch>.musllinux_1_1_<arch>.whl   stamp glibc 2.17, musl 1.1, musl_lacks []
        x86_64 and aarch64, each:   fork + exec + an open() through the hook
        alpine:3.12 alpine:3.20 centos:7 almalinux:8 ubuntu:20.04 ubuntu:24.04      2 START rows each, /etc/hostname read
        4 threads exec `true`: python:3.12-alpine3.20, centos:7, python:3.12-slim    4 START + 4 END each
        installs on Alpine 3.20 and finds hook.so, spine, bga-token
```

Two reds on the way, both in the step: glibc 2.17's `string2.h` turns `strdup` into `__strdup` at `-O2` (musl
has none, so the tag dropped: `-D__NO_STRING_INLINES`, and the stamp now names `musl_lacks`); Alma 8's `cat` runs
as coreutils' multicall argv, so the START row is matched on its tail.

Deviation: route A's cibuildwheel is not used (Decision, Rejected); `jsgate.so` is built neutral and checked, but
nothing preloads it yet (UX-1856), so CI loads only `hook.so`.

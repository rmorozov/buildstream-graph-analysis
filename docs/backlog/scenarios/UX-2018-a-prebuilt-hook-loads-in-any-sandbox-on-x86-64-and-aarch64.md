# UX-2018: a prebuilt hook loads in any sandbox, on x86_64 and aarch64

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** Ruslan on the backlog overview thread, 2026-12-11 (cibuildwheel for relocatable prebuilt hooks, "or propose better way") | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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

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

Unread: musl (no docker daemon in the session), and glibc before 2.34, where `dlsym` lives in `libdl.so.2`, not
`libc.so.6`. A preload with no `NEEDED` may not find it there.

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

A Decision naming the route with its measurements: B's load matrix above (does a `NEEDED`-free hook resolve
`dlsym` on glibc 2.17 and musl, and in a static process), and A's build time and artifacts per architecture. Then
the prebuilt wheel for x86_64 and aarch64 whose preloads load in every sandbox libc the matrix names, built in CI and
attached to a release.

## Out of Scope

Publishing to PyPI (a release-policy call for the owner). Static or `env -i` processes that load no preload.

## Acceptance Test

CI builds the prebuilt wheels for x86_64 and aarch64, and on each architecture the preloads from one wheel record
START and END in an Alpine 3.20 (musl) and a glibc 2.17 container, plus the current Ubuntu. Mutation: link the hook
against libc again (route B) or drop the musl leg from the build matrix (route A), and the musl load test reds.

## Outcome

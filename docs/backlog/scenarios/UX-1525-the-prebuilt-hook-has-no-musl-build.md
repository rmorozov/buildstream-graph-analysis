# UX-1525: the prebuilt hook has no musl build, so an Alpine or musl host cannot load it

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1521` | **Found by:** UX-1521's track B, deferred in round 182 (the brief named no verifier or breaker) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_prebuilt_preload_links_no_libc.py (UX-2018 replaced this file; the Alpine 3.12/3.20 load is a CI step in `prebuilt-portable`)

## Motivation

`UX-1521` built the prebuilt hook against glibc 2.34 and carries its label in `prebuilt.py`. A musl
host (Alpine) cannot load a glibc hook, so a portable bundle still has no capture path there.
Track B, the musl build, was split out of `UX-1521` in round 182 (its Outcome, last line).

## Decomposition

surfaces: the prebuilt hook's build script and `prebuilt.py`'s label table; the `bst-examples` job's image
guards: a musl-built hook loads and records a wrapper row on an Alpine image
gap: no musl toolchain in the build image; `UX-1521` measured glibc only
track: bounded

## Required Fix

Build the hook for musl, label it as such in `prebuilt.py`, and load it on an Alpine image in CI.

## Out of Scope

The glibc manylinux2014 build and its loads (`UX-1521`).

## Acceptance Test

On an Alpine runner the musl hook loads, and a capture under it records one wrapper row. Mutation: drop the
musl artifact from the build (red); label it glibc (red).

## Decision

Lane 4 track B, 2026-12-04, from the session's brief. Premise correction: musl has no symbol versions, so `glibc_floor`
has nothing to read; which libc the hook links is its DT_NEEDED soname (`libc.so.6` glibc; `libc.so` upstream musl,
`libc.musl-<arch>.so.1` Alpine), and the musl version is the build toolchain's, as auditwheel's musllinux policy takes it.

```text
Route:     CI builds the prebuilt wheel inside python:3.12-alpine3.20 (gcc, musl-dev; musl 1.2.5); build() stamps
           "libc" from the hook's DT_NEEDED and "musl" from `$CC -print-file-name=libc.so` run as the loader ("Version
           x.y.z" banner); wheel_platform tags a musl stamp musllinux_1_<minor>_<arch>, never manylinux; CI installs the
           wheel on python:3.12-alpine3.20 (find() returns all three) and LD_PRELOADs its hook on alpine:3.20
Rejected:  `cc -dumpmachine` ending in -musl (the compiler's target, not the hook); platform.libc_ver() (no musl in
           3.12); a hardcoded musllinux_1_2; zig cc (UX-1521); a sibling job (one job keeps the two builds' logs together)
Files:     tools/native_trace/prebuilt.py; setup.py (a comment); .github/workflows/ci.yml; docs/guides/cli.md,
           docs/guides/real-project.md; tests/unit/test_a_musl_hook_is_tagged_musllinux.py (new)
Guard:     tests/unit/test_a_musl_hook_is_tagged_musllinux.py - a hook linked to a musl soname stamps musl and tags
           musllinux; a glibc stamp keeps manylinux; CI loads the musl hook on alpine:3.20 and reads its START and END rows
Mutation:  label musl as glibc; drop the musl build step (CI)
Class:     product (R4)
Invariant: none
```

## Outcome

Track B of lane 4. Local docker readings: `apk add` is a 403 behind this machine's egress proxy, so the local build ran
in `rust:1-alpine3.20` (Alpine 3.20's gcc and musl-dev, musl 1.2.5) with `python:3.12-alpine3.20`'s interpreter
mounted, the CI step's docker line swapped for it and its other lines run verbatim (`yaml` reads the step's `run:`).

**Gap measured** (the base `096c0fd03`, `BGA_HOOK=prebuilt python -m build --wheel --no-isolation` in that container):
`bga-0.6.3-py3-none-linux_x86_64.whl`, stamp `"glibc": null` and no libc field: nothing named the hook musl, and CI
built no musl wheel. The host-built glibc hook `LD_PRELOAD`ed on `alpine:3.20`: exit 127, `Error loading shared library
ld-linux-x86-64.so.2: No such file or directory (needed by /p/hook.so)` and three `Error relocating ... __*_chk`.

**Close measured**: the same build gives `bga-0.6.3-py3-none-musllinux_1_2_x86_64.whl` with `hook.so`, `spine`,
`bga-token`, `stamp.json`; stamp `"libc": "musl", "glibc": null, "musl": "1.2.5"`; hook DT_NEEDED
`libc.musl-x86_64.so.1`. The CI load step, verbatim, on `alpine:3.20` (3.20.10): exit 0, trace log

```text
START pid=1 ppid=0 ts=985.617936186 element=unknown inv=none argv=whole cmd=sh -c cat\x20/etc/alpine-release
START pid=1 ppid=0 ts=985.618443981 element=unknown inv=none argv=whole cmd=cat /etc/alpine-release
END pid=1 ppid=0 ts=985.618511308 element=unknown inv=none utime=0.022171 stime=0.000000 ... cmd=cat /etc/alpine-release
```

`pip install --no-deps` on `python:3.12-alpine3.20` installs it and `prebuilt.find()` returns all three paths;
`python:3.12-slim` (glibc) refuses it: `is not a supported wheel on this platform`. On this glibc 2.39 host the stamp
is `"libc": "glibc", "glibc": "2.34", "musl": null`, tag `manylinux_2_34_x86_64`. `pytest -q` on the new guard, the
UX-1521 guard and `test_a_wheel_carries_its_hook_prebuilt_or_compiles_it.py`: 54 passed. The new guard inside
`rust:1-alpine3.20` (`pytest --noconftest`): 19 passed, `host_libc()` = `musl`, `musl_version(["cc"])` = `1.2.5`;
UX-1521's guard there: 3 failed (it assumes a glibc host, before and after this change).

Verifier hold (opus), answered in a second commit: an unreadable musl version tagged the wheel `linux_<arch>`, which pip
installs on glibc, and `find()` then used a hook that cannot load there. `build()` now refuses a musl hook with no
version, and `find()` refuses a stamp whose `libc` is not `host_libc()` (`os.confstr("CS_GNU_LIBC_VERSION")`, else
`/lib/ld-musl-*.so.1`; a stamp without `libc` is glibc's). `musl_version`'s two subprocesses have timeouts.

| mutation | red | count |
|---|---|---|
| M1 `LIBC_SONAMES`' musl entry labelled `"glibc"` | both musl-soname build cases, the unversioned-musl refusal | 3 failed, 16 passed |
| M2 `wheel_platform` without the musl branch | both musl-stamp tags, the never-manylinux test, both build cases | 5 failed, 14 passed |
| M3 `libc_fields` stamps `"libc": None` | both build cases, the glibc-soname case, the host-libc stamp test | 4 failed, 15 passed |
| M4 tag from the full version (`musllinux_1_2_5`) | both musl-stamp tags, the never-manylinux test, both build cases | 5 failed, 14 passed |
| M5 `musl_version` reads only the major | `test_only_a_musl_banners_version_is_read[musl...]` | 1 failed, 18 passed |
| M6 `musl_version` without the `musl libc` banner check | `test_only_a_musl_banners_version_is_read[uClibc...]` | 1 failed, 18 passed |
| M7 `"libc": "musl" if musl_version(cc) else "glibc"` | `test_a_glibc_soname_stamps_glibc_whatever_the_toolchains_musl_says` | 1 failed, 18 passed |
| M8 `build()` keeps an unversioned musl hook | `test_a_musl_hook_without_a_readable_version_is_refused` | 1 failed, 18 passed |
| M9 `find()` without the libc check | `[musl-glibc]`, `[glibc-musl]`, `[None-musl]` | 3 failed, 16 passed |
| M10 `find()`: a stamp without `libc` matches any host | `[None-musl]` | 1 failed, 18 passed |
| M11 `host_libc()` says glibc where musl's loader is | none on this glibc host; on `rust:1-alpine3.20`: `test_the_hosts_libc_is_the_interpreters` | 1 failed, 18 passed |
| CI: the musl build step's `docker run` removed (drop the artifact) | `ls dist-musl/*-py3-none-musllinux_1_*_x86_64.whl` | exit 2 |
| CI: label it glibc (the musl entry above, in the built tree) | the same `ls`: the wheel is `linux_x86_64` | exit 2 |
| CI: the host's glibc `hook.so` in the musl one's place | `docker run` exit 127, `Error relocating ... __memcpy_chk` | exit 1 |
| CI: `hook.so` truncated (musl ignores an empty preload, exit 0) | `grep '^START ...'`: no trace log | exit 2 |

**Deviation:** the Acceptance Test's "a capture under it records one wrapper row" is read as the hooked process's START
and END rows on `alpine:3.20` (UX-1521's job reads START only): a `bga snapshot` needs `bst` and `bwrap`, and no Alpine
image here carries them. The load lives in `prebuilt-portable`, not the Decomposition's `bst-examples` image. The CI
build step itself (`apk add`) has not run anywhere: CI is its first run. `prebuilt.py` grew 217 -> 274 lines, adopted
with `dev_sizes.py --adopt --force`. Two guides and a `setup.py` comment beyond the Decomposition's surfaces.

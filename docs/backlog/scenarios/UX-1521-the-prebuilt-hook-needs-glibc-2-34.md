# UX-1521: the prebuilt hook needs glibc 2.34, so a portable bundle cannot carry it

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_prebuilt_preload_links_no_libc.py (UX-2018 replaced this file; the 2.17..2.39 load is a CI step)

## Motivation

Ruslan (2026-12-01) wants a bundle that runs on any Linux for package managers. An
`LD_PRELOAD` `.so` cannot be static; the prebuilt hook built on Ubuntu 24.04 needs GLIBC_2.34
(UX-1373's measurement), so it does not load on RHEL 8 (2.28), Ubuntu 20.04 (2.31) or a musl
sandbox. `spine` and the token helper (`UX-1512`) can be static.

## Decomposition

surfaces: `setup.py`'s prebuilt wheel; `tools/native_trace/prebuilt`
guards: `objdump -T` names no symbol above the baseline
gap: the baseline (manylinux2014 = glibc 2.17) and a musl hook
track: bounded

## Required Fix

Build the hook against the chosen glibc baseline, add a musl hook, link `spine` statically,
and tag the wheel `manylinux_<baseline>_<arch>`. Keep the compile-at-capture fallback.

## Out of Scope

Distro packages.

## Acceptance Test

The highest GLIBC version in the hook's dynamic symbols is at or under the baseline.
Mutation: build on the host's glibc (red).

## Decision

Architect, 2026-12-02. Premise corrections: `spine` is already static (`prebuilt.py:76-77`); on glibc 2.39 the hook's symbols above 2.17 are `dlsym@GLIBC_2.34` and `fstat@GLIBC_2.33` (`gcc -shared -fPIC -O2 hook.c -ldl`; `objdump -T`). Split: A below; B, a musl hook, needs a musl toolchain pin and is its own row.

```text
Route:     CI builds the prebuilt wheel inside quay.io/pypa/manylinux2014_x86_64 (glibc 2.17); prebuilt.build() reads the
           hook's highest GLIBC_ version from .gnu.version_r and stamps it; setup.py tags the wheel
           manylinux_2_<stamp>_<arch> from the stamp; a CI step LD_PRELOADs the wheel's hook into `true` on almalinux:8
           (2.28) and ubuntu:20.04 (2.31)
Rejected:  `.symver dlsym@GLIBC_2.2.5` (before 2.34 dlsym lives in libdl.so.2); auditwheel (cannot lower a symbol);
           zig cc (a new toolchain); a hardcoded tag
Files:     tools/native_trace/prebuilt.py; setup.py; .github/workflows/ci.yml;
           tests/unit/test_the_prebuilt_wheel_is_tagged_by_its_hooks_glibc.py (new)
Guard:     tests/unit/test_the_prebuilt_wheel_is_tagged_by_its_hooks_glibc.py - build() stamps what objdump -T names and
           the tag follows; CI loads the wheel's hook on 2.28 and 2.31
Mutation:  build on the runner's glibc in CI; stamp a constant "2.17"
Class:     product (R4)
Invariant: none
```

Estimate ~190 lines, sonnet. Lands before UX-1512 (same files).

## Outcome

Track A. Chose the `.gnu.version_r` read in `prebuilt.glibc_floor` (stdlib `struct`) over `objdump -T`: a manylinux
image or a bare build host need not carry binutils, and `build()` runs inside `setup.py`'s isolated build. The unit
guard uses `objdump -T` as the independent reader (skipped when absent).

**Gap measured** (`gcc -shared -fPIC -O2 hook.c -ldl`, glibc 2.39, `nm -D --undefined-only`): versions needed are
2.2.5, 2.3, 2.3.4, 2.4, 2.17 (`clock_gettime`), 2.33 (`fstat`), 2.34 (`dlsym`); highest 2.34. Before: the wheel
was `py3-none-linux_x86_64` whatever the hook needed. hook.c calls nothing past 2.17 and `-ldl` is already in
`hook_argv`, so it should build under 2.17 unchanged (not run: no manylinux container here).

**Close measured**: `BGA_HOOK=prebuilt pip wheel .` on this host gives `bga-0.6.3-py3-none-manylinux_2_34_x86_64.whl`,
stamp `"glibc": "2.34"`. `pytest -n 2 -q` on the new guard and `test_a_wheel_carries_its_hook_prebuilt_or_compiles_it.py`:
23 passed. CI job `prebuilt-portable` (build in `manylinux2014_x86_64`, expect `manylinux_2_17_x86_64`, `LD_PRELOAD`
into `true` on `almalinux:8` and `ubuntu:20.04`) is not run locally.

| mutation | red | count |
|---|---|---|
| stamp the constant `"2.17"` | the stamp-equals-objdump test, the less-needing-hook test (not the wheel-name test: name and stamp still agree) | 2 failed, 6 passed |
| hardcode `manylinux_2_17_` in `wheel_platform` | the 2.28 parametrization, both below-2_5 cases, the wheel-name test | 4 failed, 4 passed |
| `glibc_floor` returns the lowest version, not the highest | the stamp-equals-objdump test, the wheel-name test | 2 failed, 6 passed |
| `setup.py` returns the host `linux_<arch>` and ignores the stamp | the wheel-name test | 1 failed, 7 passed |
| `wheel_platform` without the 2_5 clamp (review fix) | `test_a_hook_needing_less_than_2_5_is_tagged_manylinux_2_5[2.3.4]` and `[2.4]` | 2 failed, 6 passed |
| the CI load step as first written (`LD_PRELOAD` into `true`, exit code only), run with an empty `hook.so` | ld.so prints "cannot be preloaded ... ignored" and the step exits 0; the fixed step (stderr grep plus the hook's `START` line in `BST_TRACE_LOG`) exits 1; the real host-built `hook.so` exits 0 | local shell harness around `/usr/bin/true` |
| build on the runner's glibc in CI (Decision's mutation) | not runnable here: the CI `ls ...manylinux_2_17_x86_64.whl` and the 2.28/2.31 load go red on a 2.34 hook | CI only |

Review fixes: `glibc_floor` split into `elf_sections` and `verneed_labels` (longest function back to 26; `file_lines` 131 -> 192
adopted with `dev_sizes.py --adopt --force`); `real-project.md` install glob now `manylinux_*.whl`; `wheel_platform` clamps to
`manylinux_2_5`.

Breaker fix: `-Wl,-z,pack-relative-relocs` made a hook needing `GLIBC_ABI_DT_RELR` (glibc 2.36) tagged `manylinux_2_34`, the regex dropping non-numeric labels; `GLIBC_ABI_LABELS` now maps DT_RELR 2.36, GNU2_TLS and DT_X86_64_PLT 2.40 (absent from 2.39's `libc.so.6`, present in 2.40's), and an unknown `GLIBC_*` label raises. Mutation: DT_RELR entry dropped -> 2 failed, 14 passed (the table test and the real `-z pack-relative-relocs` build).

Track B (the musl hook) is deferred to UX-1525.

**Deviation:** six files beyond the Decision's list (two docs guides, conftest skip reason, the docs-only job set, the existing wheel-tag test); track B (the musl hook) deferred to UX-1525; the breaker's DT_RELR label fix (prebuilt.py 192 -> 205 lines, owner approved 2026-12-02).

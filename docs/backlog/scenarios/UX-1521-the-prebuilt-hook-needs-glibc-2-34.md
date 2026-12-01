# UX-1521: the prebuilt hook needs glibc 2.34, so a portable bundle cannot carry it

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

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

## Outcome

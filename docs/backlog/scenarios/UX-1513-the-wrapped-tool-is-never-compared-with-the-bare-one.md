# UX-1513: a wrapped tool is never compared with the bare one, so each linker grammar needs its own test

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

16 of the 73 defects were argv grammar: gold's boolean `--threads`, lld's last-wins rule
through `@rsp`, `-t`, `-flavor` at argv[1], COFF `/threads:`, ThinLTO's own count, `--`.
Three are still open on #361 (`ninja -- -t`, `ninja -C -j8`, `-plugin-opt=jobs=8` inside a
gold `@rsp`). Each landed with a test for its one shape; Ruslan's finding on `-C -j8` asked
for a bare/wrapped comparison.

## Decomposition

surfaces: a new guard over `tools/native_trace/wrappers/`; the pinned clients from `tools/compat_clients.py`
guards: exit status, outputs and peak threads, bare against wrapped
gap: a generator of argv shapes per tool (options taking a value, `--`, `@rsp`, flavors)
track: bounded

## Required Fix

One parity guard: for each wrapped tool and a generated set of argv shapes, run the bare
tool and the wrapped one under `make -jN` and compare exit status, output files and peak
threads (wrapped peak at or under N; bare and wrapped otherwise equal).

## Out of Scope

New wrappers.

## Acceptance Test

The three open #361 shapes are cases and pass. Mutations: let the wrapper treat `-C`'s
value as a width (red), drop the `--` boundary (red).

## Decision

## Outcome

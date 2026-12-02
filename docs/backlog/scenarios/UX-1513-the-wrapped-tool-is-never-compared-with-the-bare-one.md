# UX-1513: a wrapped tool is never compared with the bare one, so each linker grammar needs its own test

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** mechanical | **Reading:** container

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

Architect, 2026-12-02. Premise correction: the three #361 shapes the Motivation calls open are fixed and guarded - ninja `-C -j8` and `-- -t` bare against wrapped in `tests/unit/test_a_wrapped_ninja_reads_its_argv_as_ninja_does.py` (UX-1487), gold `@rsp` `-plugin-opt=jobs=` at `tests/unit/test_a_linkers_width_is_its_last_word.py:151-172`. The row stands as the generic guard that retires per-grammar tests.

```text
Route:     one seeded parity guard: a per-tool argv grammar table (options taking a value, `--`, nested @rsp,
           flavor at argv[1], width flags before/after) yields 8 shapes per tool per seed; each runs bare and
           wrapped under make 4.4 -j4 through jobserver_peak's width-logging shim before the real pinned tool
           (ninja 1.13, lld 22, gold); compare exit status, output sha256, summed width (wrapped <= 4)
Rejected:  hypothesis-driven shapes (real tools ~1 s a run blow the tier; a seed replays); an argv-text oracle
           (compares the wrapper with itself); per-grammar tests (the status quo this retires)
Files:     tests/wrapper_argv_shapes.py (new); tests/unit/test_a_wrapped_tool_matches_the_bare_one.py (new);
           tests/unit/test_a_wrapped_ninja_reads_its_argv_as_ninja_does.py (its CASES become pinned shapes); tests/tiers.py
Guard:     tests/unit/test_a_wrapped_tool_matches_the_bare_one.py - per (tool, shape): same exit, same bytes, peak <= N
Mutation:  drop C from bga_ninja_scan's `[dfjklwC]`; delete `--) break`; drop bga_rsp's `--` inlining
Class:     product (R4)
Invariant: none
```

Estimate ~200 test lines, opus.

## Outcome

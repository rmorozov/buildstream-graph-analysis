# UX-1522: clang's LLVM 22 jobserver, meson/samurai, `cmake --build` and the aarch64 client pins have no guard

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

Round 181 guarded make 4.4, ninja 1.13, cargo and lld 22 (`UX-1480`..`UX-1484`). LLVM 22's
jobserver client is in clang's driver, which nothing runs; meson's samurai and `cmake --build`
are unguarded; only ninja has an aarch64 pin.

## Decomposition

surfaces: `tools/compat_clients.py` pins; new guards beside `test_ninja_1_13_joins_the_pool_on_both_auth_styles.py`
guards: peak at or under the ceiling, every client finishes
gap: the staging budget (Ruslan: a few minutes per PR)
track: bounded

## Required Fix

Pin and guard each client as round 181 did; measure the staging time against the budget.

## Out of Scope

Writing new wrappers for them.

## Acceptance Test

Each client keeps its peak at or under the ceiling. Mutation: a wrapper that never releases
(red per client).

## Decision

Architect, 2026-12-02. Premise corrections: no client has an aarch64 pin, ninja included (`compat_clients.py`: "x86_64 only"); clang, samurai and cmake are not wrapped, so the guard's mutation is the pool's, not a wrapper's. A researcher first confirms LLVM 22's clang driver reads the jobserver; if not, clang's test is a canary like lld's.

```text
Route:     compat_clients.PINS keyed {arch: {tool: pin}}; x86_64 gains clang 22, meson + samurai, cmake 4.1.2; aarch64 a
           row per tool, read on the Graviton runner; one guard per client in round 181's shape (width-logging shim,
           make 4.4 -jN, peak <= N, every job done); staging seconds per client recorded against the budget
Rejected:  one combined guard (a red names no client); aarch64 in the PR matrix (no runner); new wrappers
Files:     tools/compat_clients.py; tests/jobserver_peak.py; tests/unit/test_clang_22_joins_the_pool.py,
           tests/unit/test_samurai_under_meson_joins_the_pool.py, tests/unit/test_cmake_build_stays_under_the_ceiling.py (new); tests/tiers.py
Guard:     each new test: peak <= ceiling and all jobs done
Mutation:  a pool that never returns a token; strip the auth from MAKEFLAGS
Class:     product (R4)
Invariant: none
```

Estimate ~260 lines, sonnet.

## Outcome

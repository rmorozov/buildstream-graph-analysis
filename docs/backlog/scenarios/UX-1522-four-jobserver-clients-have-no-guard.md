# UX-1522: clang's LLVM 22 jobserver, meson/samurai, `cmake --build` and the aarch64 client pins have no guard

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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

## Outcome

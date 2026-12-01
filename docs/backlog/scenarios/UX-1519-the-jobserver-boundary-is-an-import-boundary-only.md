# UX-1519: the jobserver is an import boundary only, with its client outside it and one 1,680-line module inside

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1511`, `UX-1518` | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`UX-901` left open whether the boundary is an import or a process. Today the wrappers live
under `tools/native_trace/wrappers/`, `bwrap_shim.py` names the jobserver 96 times, and
`tools/jobserver/pool.py` is 1,680 lines holding controller, broker, admission and shutdown.

## Decomposition

surfaces: `tools/jobserver/`; `tools/native_trace/wrappers/`; `tools/native_trace/bwrap_shim.py`
guards: the package stands alone with its client and shim policy; an import guard per actor module
gap: process or import boundary
track: judgement

## Required Fix

Decide import or process boundary, with a measured cost per tick for each. Move the client
and the shim's jobserver policy into the package. Split `pool.py` along its actors.

## Out of Scope

Moving the code to another repository.

## Acceptance Test

The package runs its own tests with no `bga` import. Mutations: import the tracer from an
actor module (red), leave a wrapper outside the package (red).

## Decision

## Outcome

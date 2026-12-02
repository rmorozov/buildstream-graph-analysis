# UX-1519: the jobserver is an import boundary only, with its client outside it and one 1,680-line module inside

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1511`, `UX-1518` | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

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

Architect, 2026-12-02. Premise correction: pool.py is 1,709 lines; 56 test files import `tools.jobserver.pool` directly.

```text
Route:     import boundary unless the track's first step reverses it (a per-tick in-process call against one Unix-socket
           round trip at 1,000 elements); move the wrappers and token.c under tools/jobserver/client/, the shim's policy
           to tools/jobserver/shim_policy.py, split pool.py into _io, audit, controller, broker, admission, shutdown;
           pool.py goes; the harness patches the actor modules through one tuple
Rejected:  process boundary (pid map and CPU sampler become IPC each tick; proxy fds come from the spawning process);
           pool.py as a re-export facade (patching pool.os stops reaching broker.os, silently); splitting early
Files:     tools/jobserver/{_io,audit,controller,broker,admission,shutdown,shim_policy}.py (new); pool.py (removed);
           __init__.py, lifecycle.py, ledger.py; tools/native_trace/wrappers/ and token.c (moved); prebuilt.py; setup.py;
           bwrap_shim.py; the tracer (wrapper path); tests/jobserver_harness.py; tests importing pool;
           tests/unit/test_the_jobserver_package_stands_alone.py; tests/unit/test_only_the_tracer_reaches_the_jobserver.py
Guard:     tests/unit/test_the_jobserver_package_stands_alone.py - the package's tests in a subprocess whose meta-path
           finder refuses bga and the tracer; each actor module imports stdlib and siblings only; no client file outside
Mutation:  import the tracer from broker.py; leave ninja in native_trace/wrappers; harness patches pool only
Class:     product (R4)
Invariant: unchanged - UX-1510's walk passes with only its patch targets moved
```

Estimate ~1,700 moved + 250 new lines, opus. Runs last, after every row editing pool.py.

## Outcome

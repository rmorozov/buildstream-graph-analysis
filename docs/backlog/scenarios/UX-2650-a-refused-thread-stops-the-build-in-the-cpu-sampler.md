# UX-2650: a refused sampler thread stops the build

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 246's breaker, seen beside round 245's on the same file and class (`UX-2414`), 2026-12-22 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/bst_native_build_tracer.py` · capacity

**Guard:** `tests/unit/test_a_failed_copy_ends_no_other_copy.py`

## Motivation

`ElementCpuSampler.__enter__` calls `Thread.start()` unguarded. On a host at its process limit that raises
`RuntimeError: can't start new thread`, and the capture stops before the build runs, for a sampler documented as
best-effort. An unwritable samples file already degrades to no series one statement above.

Round 245's line under the same path and class is a different defect, in a prototype that is not on main (its seed is
below the Decision's formula); it belongs to `UX-2211`.

## Decomposition

surfaces: `ElementCpuSampler.__enter__` and `HostSampler.__enter__` in `tools/bst_native_build_tracer.py`
inputs: `Thread.start` raises, `Thread.start` succeeds
gap: a best-effort sampler whose start is not best-effort

## Decision

In [`UX-2632`](UX-2632-a-torn-invocation-row-kills-the-whole-report.md): one Decision for round 251.

## Required Fix

A refused thread leaves the capture running with no series, and the capture says the series is missing.

## Out of Scope

The `UX-2211` prototype's seed; retrying the start.

## Acceptance Test

In the container: with `threading.Thread.start` patched to raise, both samplers enter and exit and the build runs; a
mutation that lets the error out reddens it.

## Outcome (round 251, 2026-12-23) — 🟢 Done

**Premise:** held: a refused `Thread.start` ended the capture before the build.

### The gap and the close, measured

```text
Thread.start raising    main  RuntimeError, no build    here  the build runs, one line for each sampler, no series
```

### Mutations verified red and reverted

The guard removed from either sampler reddens `test_a_failed_copy_ends_no_other_copy.py`. The whole list is in `UX-2632`'s Outcome.

### Deviation from the Required Fix

`HostSampler` had the same start and has the same guard. The pool's own threads are a line in `docs/audits/round-251.md`.

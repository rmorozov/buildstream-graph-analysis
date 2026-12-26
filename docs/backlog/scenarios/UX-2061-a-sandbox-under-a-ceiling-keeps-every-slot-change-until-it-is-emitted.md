# UX-2061: a sandbox under a ceiling keeps every slot change until it is emitted

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** UX-1859 | **Found by:** round 213 breaker on the Codex #417 answer 41c00e086, 2026-12-13 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3761; the guard is that row's

## Motivation

41c00e086 computes a sandbox's residual by replaying its job-slot log. With a ceiling set, `box.ops` keeps every
bump and mark until the sandbox is emitted. Breaker `pe-attack/scale.py` (8 jobs at once, half under a named `-j8`,
slack 1.0): 20k jobs 3.0 MB with no ceiling and 5.3 MB at ceiling 4; 200k jobs 2.8 MB against 31.8 MB (159 B a job).
A 1M-job element would hold about 160 MB. The fold was built to stream in bounded memory (UX-1565); results were
right at both sizes.

## Decomposition

surfaces: tools/native_trace/pool_escapes.py (the per-sandbox log and its replay)
input classes: no ceiling, ceiling with no named make, ceiling with named makes settled early or late
guards: traced peak at 200k jobs, ceiling 4, within 2x the no-ceiling run; the residual unchanged
track: judgement - drop ops older than the slack once their marks settle, or keep a running residual

## Required Fix

Per-sandbox memory under a ceiling is bounded by the jobs alive within the slack, not by the jobs run.

## Out of Scope

- The fold's whole-input path (43 MB at 20k jobs fed at once): declined, it is not the streaming path.

## Acceptance Test

At 200k jobs and ceiling 4 the traced peak is under 6 MB and the sandbox row reads 16 of 32 as now; keeping every op
reddens the bound.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3761`](UX-3761-a-token-waits-for-nobody-or-a-tick-grows-with-the-build-and-the-pool-runs-below-its-size.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): Fold with 8 jobs at once under one make, tracemalloc (~156 B a job).

```text
jobs 20000 ceiling None: traced peak 0.2 MB, box.ops None
jobs 20000 ceiling 4: traced peak 3.2 MB, box.ops 59689
jobs 100000 ceiling None: traced peak 0.2 MB
jobs 100000 ceiling 4: traced peak 15.6 MB, box.ops 299689
```

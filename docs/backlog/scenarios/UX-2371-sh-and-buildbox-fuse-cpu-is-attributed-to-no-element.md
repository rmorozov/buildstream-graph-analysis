# UX-2371: `sh` and `buildbox-fuse` CPU is attributed to no element

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2370 | **Found by:** UX-2370's reading (bga-bench run 50503098503), 2026-12-19 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

On `13-mixed-graph`, CodSpeed x64, run 50503098503: processes named `sh` burned at least 13.2 s at the safe cap and
33.2 s at 8 builders, and `buildbox-fuse` 17.8 s and 39.5 s. Plane 2's per-element CPU moved +3 s between the same
arms, and its six top binaries (cc1, as, cmake, gcc, ld, make) already sum to it within 0.7 s, so no `sh` CPU is in
it. At 8 builders that is 91 s of 210 s host CPU (43%) that bga charges to nobody, and it is the whole of the +31%.
The likely `sh` is each narrow element's `generate.sh`: dash's `printf` builtin writes one unbuffered line at a time,
43,200 writes per element through the FUSE view, each a round trip to `buildbox-fuse`. That is inferred, not read.

## Decomposition

surfaces: `tools/bst_native_build_tracer.py` (`binary_cost`), the hook's per-process CPU, `tools/patched_cpu.py`'s sampler
inputs: a shell loop inside the sandbox, a FUSE-backed write storm, `buildbox-fuse` itself (outside every element)
journey: the capture journey's per-element CPU; extends `UX-2370`'s split
gap: shell and sandbox-layer CPU is real host CPU that no element's measured CPU holds

## Required Fix

Name which `sh` it is (the sampler keeps `cmdline` and whether the pid sits under a `buildbox-run`), then either
count it in the element's measured CPU or state on the page that sandbox-layer CPU is outside it, with its size.

## Out of Scope

Rewriting the example's generator (that removes the witness, not the gap).

## Acceptance Test

A capture whose element runs a CPU-bound shell loop reports that CPU in `binary_cost`, or says it does not.

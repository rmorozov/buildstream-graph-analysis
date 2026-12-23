# UX-2633: an old samples file that cannot be replaced is reported as this build's

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** UX-2440's breaker pass on the code (failure 4), 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`bga capture run --cpu-samples` naming an old file on a read-only mount: the sampler cannot open it, says nothing, and
the report reads the old rows. A one-sandbox build was published with the earlier build's 2.11 s and 6 views in
`cpu_time.sandbox_daemons`, `reason: null`. `cpu_time.per_element_series` is stale the same way, and was before UX-2440.

## Decomposition

surfaces: `ElementCpuSampler.__enter__` and the report step of `bga capture run` in `tools/bst_native_build_tracer.py`
inputs: an old file on a read-only mount, an old file in a directory without write permission, a new path that is writable
gap: a sampler that wrote nothing leaves a file whose rows a reader takes as this run's

## Required Fix

When the sampler could not open its file, the capture says so in one line and its report reads no samples from that path.

## Out of Scope

`bga capture report` on a file the user names: nothing there says which build it came from.

## Acceptance Test

In the container: a capture whose `--cpu-samples` is an old, unwritable file publishes neither block and prints the
line; a mutation that reads the path anyway reddens it.

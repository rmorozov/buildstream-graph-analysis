# UX-2684: a CPU or host samples file refused by a full disk is never named, and the capture exits 0

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 251's breaker pass on the head joined with `UX-2440`, 2026-12-23, pre-existing | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_refused_samples_file_is_named.py`

## Motivation

`--cpu-samples` on a 64 KB tmpfs filled 4 s into the build: exit 0, no `lost_records`, the second element's series
missing. Main does the same. `UX-1827` names every other record a refused write cuts; both samplers' `_write` drops the
error. The sandbox daemons' block alone says its final read could not be written.

## Decomposition

surfaces: `HostSampler`, `ElementCpuSampler` and `_run_and_report`'s `lost_books` in `tools/bst_native_build_tracer.py`
inputs: refused at the open, at the header, mid build, and once with the space back after it; each sampler alone
gap: `_write` returns whether a row landed and nobody keeps the answer
track: judgement

## Decision

Taken with [UX-2633](UX-2633-an-old-samples-file-is-reported-as-this-builds.md)'s, whose Route, Invariant and Attacks hold for both.

## Required Fix

A samples file with a refused write is in `lost_records`, is told on stderr, and the finished build exits 1.

## Out of Scope

A sampler whose thread could not start (`UX-2650`); a host with no `/proc/meminfo`.

## Acceptance Test

A capture whose samples file sits on a full tmpfs names it in `lost_records` and exits 1; on a healthy disk it exits 0.
A mutation that drops the kept refusal reddens it.

## Outcome (round 260, 2026-12-23) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

`--cpu-samples` and `--host-samples` on a file refused mid build:

```text
main   exit 0, no `lost_records`, the later element's series missing with no reason
here   exit 1, the file named on stderr and in `lost_records`, the rows it did take read
```

### Mutations verified red and reverted

3: the kept refusal dropped, kept for the CPU sampler alone, kept for the host sampler alone.

### Deviation from the Required Fix

None.

# UX-2633: an old samples file that cannot be replaced is reported as this build's

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** UX-2440's breaker pass on the code (failure 4), 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_refused_samples_file_is_named.py`

## Motivation

`bga capture run --cpu-samples` naming an old file on a read-only mount: the sampler cannot open it, says nothing, and
the report reads the old rows. A one-sandbox build was published with the earlier build's 2.11 s and 6 views in
`cpu_time.sandbox_daemons`, `reason: null`. `cpu_time.per_element_series` is stale the same way, and was before UX-2440.

## Decomposition

surfaces: `ElementCpuSampler.__enter__` and the report step of `bga capture run` in `tools/bst_native_build_tracer.py`
inputs: an old file on a read-only mount, an old file in a directory without write permission, a new path that is writable
gap: a sampler that wrote nothing leaves a file whose rows a reader takes as this run's

## Decision

With `UX-2684`, the same writes refused later:

```text
Route:     Each sampler keeps the first error the OS gave its file (`refused`), and whether the file was ever opened. Once
           the samplers have left, the capture adds each to its lost records (`UX-1827`): named on stderr and in
           `lost_records`, exit 1 for a finished build. A CPU samples file that was never opened is not read, and an
           old file is removed where it may be, as a report's is (`_book`): `bga analyze` finds a host series by its place. One refused later holds this build's rows, a missing tick being unsampled.
Rejected:  Two captures at once on one samples path: refused nowhere, like any output path given twice.
Files:     tools/bst_native_build_tracer.py
Size:      45
Guard:     test_a_refused_samples_file_is_named.py
Mutation:  read the path anyway; leave the old file; drop the kept refusal; keep it for one sampler alone
Class:     product (R1, R4)
Invariant: No row read as this build's was written by an earlier one, and no refused write of a sampler goes unsaid.
Proof:     "did this capture open it": the sampler's own handle, set once before its thread starts.
```

## Attacks

Breaker design pass (opus, 2026-12-23), with UX-2530's; no new High. It covers `UX-2684` too.

1. **Medium · identity** - an old host series stays where `bga analyze` looks for this run's. A: removed where it may be.
2. **Medium · signal** - an interrupted capture leaves by another path. A: the refusals are read in the `finally`.
3. **Medium · unrun-mode** - `/dev/full` or a FIFO read back does not end. A: only a regular file is read.
4. **Low · failed-write** - NFS refuses at the close alone. A: `close`'s error is kept; a `ValueError` of a file closed
   under a thread is not.
5. **Low · identity** - a refused write names no file. A: the sampler sets it.
6. **Low · ordering** - two captures at once on one path. Declined; see Rejected.
7. **Medium · ordering** (Codex, on the code) - Ctrl-C while a sleep lock is waited for leaves before either sampler opens
   its file, and no refusal says so. A: both files are opened before any wait, as the build log is.

## Required Fix

When the sampler could not open its file, the capture says so in one line and its report reads no samples from that path.

## Out of Scope

`bga capture report` on a file the user names: nothing there says which build it came from.

## Acceptance Test

In the container: a capture whose `--cpu-samples` is an old, unwritable file publishes neither block and prints the
line; a mutation that reads the path anyway reddens it.

## Outcome (round 260, 2026-12-23) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

An old samples file on a read-only mount, one-element build:

```text
main   the earlier build's rows in `cpu_time.sandbox_daemons` and `per_element_series`, `reason: null`, exit 0
here   both blocks null with a reason, the file in `lost_records` and on stderr, the old file gone where it may be, exit 1
```

### Mutations verified red and reverted

5: the path read anyway for the series, for the daemons, or for a device, the old file kept, and the files opened only when
the samplers start (both kinds of file).

### Deviation from the Required Fix

Wider: a finished build exits 1, as for every other lost record (`UX-1827`).

# UX-2802: a capture refused before its build empties the earlier log

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 260's breaker, second sighting of its file and class (`UX-2414`), 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/bst_native_build_tracer.py` · failed-write

**Guard:** `tests/unit/test_a_capture_reports_its_own_build.py`

## Motivation

Since `UX-2530` an earlier `--wrapped-log` is emptied before the pool opens. With ENOSPC as the pool opens, that log is left at 0 of 123 lines
and no build ran; main keeps it. Beside it, on main too: `bga snapshot` keeps a run directory when the shim's log opens and its first line is
refused (`.bga/runs` filled to its last block), though no build began. The `--cpu-samples` and `--host-samples` files are emptied at the
same place, and one that refuses to open goes unsaid when the pool then fails.

## Decomposition

surfaces: `run_traced_build` in `tools/bst_native_build_tracer.py`, `_no_build_began` in `tools/bga_snapshot.py`
inputs: a pool that cannot open, a log whose first line is refused, a log refused later
gap: the log is emptied before the last thing that can refuse, and an empty log is not told from one cut short

## Decision

Designed with [UX-2803](UX-2803-an-old-invocation-log-is-reported-as-this-builds.md), whose Decision and Attacks cover this row.

## Required Fix

A capture refused before its build leaves the earlier log as it was, and a snapshot whose build never began leaves no directory.

## Out of Scope

A log refused once `bst` runs (`UX-2682`).

## Acceptance Test

A pool made to raise ENOSPC beside an earlier log: the log is unchanged; a mutation that empties it first reddens it (container).

## Outcome (round 272, 2026-12-23) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

ENOSPC as the pool opens, beside an earlier file at each named path; then a snapshot whose log is refused at its first line:

```text
        the earlier log, samples and rows            the snapshot
main    log and samples left at 0 bytes              its directory kept, though no build began
here    each as it was                               no directory; "no build was started", exit 1
```

### Mutations verified red and reverted

The raw log emptied early, a new empty file kept, a refusal told as a partial build, the snapshot not asking: in `UX-2803`'s list.

### Deviation from the Required Fix

A script whose log is refused before `bst` exits 1; it was 2.

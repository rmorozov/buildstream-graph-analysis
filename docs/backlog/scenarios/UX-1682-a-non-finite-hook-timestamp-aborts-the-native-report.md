# UX-1682: a non-finite hook timestamp aborts the native report

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 192 breaker / verifiers, 2026-12-04 | **Serves:** — | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_torn_run_still_leaves_its_report.py`

## Motivation

`stream_trace_events` in `tools/bst_native_build_tracer.py` (~line 3786) computes `int(round((rusage["utime"] + rusage["stime"]) * 1e6))`. A hook line whose `utime` is nan or inf raises (ValueError on nan, OverflowError on inf) and aborts the whole report. `binary_cost`'s `_ns` (~line 5227) raises the same way on a NaN or inf timestamp. One malformed line costs the whole analysis. Pre-existing on main; found by round 192's breaker and verifiers.

## Decomposition

Surfaces: `stream_trace_events` (`utime`, `stime`, `cutime`, `cstime`, ~3786 and ~3803); `_ns` (~5227). Input classes: finite values; `utime` nan; `utime` inf; a timestamp nan; a timestamp inf.

## Decision

In [`UX-2632`](UX-2632-a-torn-invocation-row-kills-the-whole-report.md): one Decision for round 251.

## Required Fix

A line with a non-finite value in any numeric hook field is dropped as malformed, as a line of bad JSON is. The report says how many lines it dropped. The rest of the trace is read.

## Out of Scope

The hook's own emission of the values. The spine's record format.

## Acceptance Test

A fixture trace with one line whose `utime` is nan, one whose `utime` is inf, and one whose timestamp is nan: `bga analyze` on it exits 0 and reports three dropped lines, and its report equals the one for the same fixture without those lines. A mutation that removes the finite check reddens the guard the implementer names here.

## Outcome (round 251, 2026-12-23) — 🟢 Done

**Premise:** held: one `utime=nan` or `inf`, or a `ts=nan`, ended the report with a ValueError or an OverflowError.

### The gap and the close, measured

```text
three bad lines    main  ValueError    here  exit 0, "3 process record(s)", the rest equal to the trace without them
```

### Mutations verified red and reverted

The range check removed, for finite values, integers and escapes, and the count removed: each reddens `test_a_torn_run_still_leaves_its_report.py`. The whole list is in `UX-2632`'s Outcome.

### Deviation from the Required Fix

Wider: a number past 64 bits once scaled is dropped too, and `bga analyze` says the count on stderr and in `plane2_coverage.unreadable`.

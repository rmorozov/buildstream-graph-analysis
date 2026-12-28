# UX-1836: a raw-log reader that fails to start skips the copies after it

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1590` | **Found by:** round 202's breaker on the UX-1590 review fix (pre-existing on its parent) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_failed_copy_ends_no_other_copy.py`

## Motivation

`publish_raw_log` calls `progress.raw_log_ready()` outside its try, and `copy_out` catches only `PublishInterrupted`
and `KeyboardInterrupt`. A callback that raises anything else (`RawLogCompressor.start` raises
`RuntimeError("can't start new thread")` at a thread limit) leaves `copy_out` after the raw log moved: argv,
diagnostics (not even created empty), the diagnostics stderr, invocations, the jobserver ledger and decisions are
lost. Interrupted, `CaptureInterrupted` carries `refused=None`; clean, a bare RuntimeError escapes after the scratch
is gone. Measured with the raise injected (not a real thread limit): argv, invocations and diag MISSING in raise,
raise:clean and the parent tree; 20/11/276 bytes in the controls (`/mnt/project-files/round-202-filings/ux1836/sidecars.py`).

## Decomposition

surfaces: `publish_raw_log` and `copy_out` in `tools/bst_native_build_tracer.py`, `RawLogCompressor.start`
guards: a reader that raises at start, interrupted and clean; the copies after it all land
gap: a failed reader start is not a failed publish, but it ends the teardown
track: judgement

## Decision

In [`UX-2632`](UX-2632-a-torn-invocation-row-kills-the-whole-report.md): one Decision for round 251.

## Required Fix

A reader that fails to start is reported and leaves the plain log published; every later copy still runs.

## Out of Scope

A second interrupt (`UX-1590`); a failed small copy (`UX-1827`).

## Acceptance Test

`sidecars.py raise` and `raise:clean` read every sidecar present and the failure named. Mutation: let the raise escape `copy_out` again (red).

## Outcome (round 251, 2026-12-23) — 🟢 Done

**Premise:** held: with a reader that raises, argv, invocations and diagnostics were missing on main.

### The gap and the close, measured

```text
sidecars.py raise, raise:clean    main 7fcf16725  argv, invocations, diag missing    here  all present, the failure named
```

### Mutations verified red and reverted

The `raise` let out of `publish_raw_log`, and the thread kept after a refused start, each redden `test_a_failed_copy_ends_no_other_copy.py`. The whole list is in `UX-2632`'s Outcome.

### Deviation from the Required Fix

None. `bga snapshot` packs the log in its second pass, after the report.

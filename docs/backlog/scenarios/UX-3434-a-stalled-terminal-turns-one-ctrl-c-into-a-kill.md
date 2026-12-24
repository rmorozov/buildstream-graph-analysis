# UX-3434: one Ctrl-C kills a build that is ending, when the terminal stops taking output during the grace

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-3433`'s breaker, round 299, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`by_itself` notes `lapsed_at`, then writes its line, then `escalate` sends SIGTERM. With a stalled reader the write waits `STALL_S` = 2 s, longer than the
`PAIR_S` = 1 s in which an outer SIGTERM is the lapse's. `docs/audits/data/round-299-stalled-reader/stall.py`: Ctrl-C once, Ctrl-S 1.5 s later, grace 3 s, a `bst`
that needs 4 s after SIGTERM, on `e42c425a9` and on main `984364401`:

```text
ctrl-s two    3.01 inner wait over; 5.33 outer SIGTERM, 2.32 s since the lapse, counted; bst killed
ctrl-s one    killed (a script's capture, whose shim is the inner one)
none          stopped
ctrl-s        stopped, with STALL_S at 0.4
```

## Decomposition

surfaces: `_Stop.by_itself` and `escalate` in `tools/bst_run_wrapped.py`; `Owner._on` in `tools/capture_owner.py`; `STALL_S` in `tools/stdio_sink.py`
inputs: Ctrl-S on a terminal, a full pipe; one capture of a script and two; a real second Ctrl-C while the line waits
journey: press Ctrl-C once with the terminal stopped, and keep `bst`'s summary
gap: two clocks, and the shorter one starts before a wait the longer one allows
track: judgement

## Required Fix

An outer capture's SIGTERM is the lapse's however long our own line waited for a reader. A real second Ctrl-C still ends the SIGTERM step.

## Out of Scope

A capture the host kept off the CPU for a second.

## Acceptance Test

`stall.py ctrl-s one`, `ctrl-s two` and `pipe two` end with `stopped`; a second Ctrl-C ends the step. Noting the lapse before the write alone reddens it.

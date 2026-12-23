# UX-1796: a flush cut by exit_group leaves a truncated block

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker on `#380` at `f6b0dc76`, caught up on main, 2026-12-06 (`/mnt/project-files/steward-breaker-2026-12-04/brk380d/REPORT.md`), pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_torn_run_still_leaves_its_report.py`

## Motivation

A thread that calls `exit_group` while another thread's `writev` of a window is in flight cuts the write short: the
log keeps a block whose `unique=` promises more paths than follow.

```text
exitrace.py HOOK 100 x|e|s   a truncated block 2-5/100, head and main alike
```

## Decomposition

surfaces: `tools/native_trace/hook.c` (`write_open_record`), `tools/bst_native_build_tracer.py` (`parse_open_records`)
guards: `exitrace` 100 runs; a truncated block read as one
gap: a block's header and paths are one write the kernel may cut
track: judgement

## Decision

In [`UX-2632`](UX-2632-a-torn-invocation-row-kills-the-whole-report.md): one Decision for round 251.

## Required Fix

A cut block is never read as whole: the reader counts its paths against `unique=` and says what it dropped.

## Out of Scope

Making the write uncuttable.

## Acceptance Test

`exitrace` 100 runs, every truncated block reported, none counted as whole. Mutation: the check removed (red).

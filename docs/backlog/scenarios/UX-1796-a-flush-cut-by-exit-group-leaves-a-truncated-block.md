# UX-1796: a flush cut by exit_group leaves a truncated block

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker on `#380` at `f6b0dc76`, caught up on main, 2026-12-06 (`/mnt/project-files/steward-breaker-2026-12-04/brk380d/REPORT.md`), pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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

## Outcome (round 251, 2026-12-23) — 🟢 Done

**Premise:** held: 2 to 5 blocks in 100 runs were cut, and read as whole.

### The gap and the close, measured

```text
exitrace.py x, e and s, 300 runs each    here  900 of 900 told right, no partial path kept
```

### Mutations verified red and reverted

The count against `unique=` removed reddens `test_a_torn_run_still_leaves_its_report.py`. The whole list is in `UX-2632`'s Outcome.

### Deviation from the Required Fix

None. The run found that a flush at exit can race a refill of the same window; that is the hook's, `UX-2680`.

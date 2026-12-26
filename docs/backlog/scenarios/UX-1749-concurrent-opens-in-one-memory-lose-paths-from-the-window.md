# UX-1749: concurrent opens in one memory lose paths from the window

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker on `#380` at `f6b0dc76`, caught up on main, 2026-12-06 (`/mnt/project-files/steward-breaker-2026-12-04/brk380d/REPORT.md`), pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — read again on `e9256cf33` and gone; no code changed here

## Motivation

`record_open` inserts into the window's hash table and arena with no lock, so threads or sharing children opening at
once overwrite each other's slots and bytes: a path is lost, or a block's `unique=` runs past the paths that follow.

```text
swallow.py <repo> HOOK 100 (8 owner threads open u0..u7 at once)   a path lost 96/100 head, 95/100 main
check.py HOOK 300 bin/fstorm 8 1 U                                 corrupt block 244/300 head, 250/300 main
```

`UX-1787` made the three counters atomic and left the arena out of scope.

## Decomposition

surfaces: `tools/native_trace/hook.c` (`record_open`, `flush_open_window`, `write_open_record`)
guards: eight threads opening eight paths at once, every path in the record, every block well formed
gap: the arena and its table are shared by every opener in the memory with no ordering
track: judgement

## Required Fix

Every path any opener in the memory recorded is written, once per window, in a well-formed block.

## Out of Scope

A process killed mid-insert (`UX-1786`'s class).

## Acceptance Test

`swallow.py` 100/100 with every path; `fstorm 8 1 U` 0 corrupt in 300. Mutation: the fix reverted (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

No longer happens on main. No code changed in this round, so no mutation.

Read again on `e9256cf33` (gone): brk380d `check.py HOOK 300 fstorm 8 1 U` (parser regex widened for new header fields) and `swallow.py HOOK 100`.

```text
page:    300  rc=0 child:10/1img corrupt=0 missing=0   (pid-only the same)
page: next process r2 lost 0/100, a thread path lost 0/100
```

Control: hook built at f6b0dc76: corrupt blocks in 263/300, a thread path lost 94/100.

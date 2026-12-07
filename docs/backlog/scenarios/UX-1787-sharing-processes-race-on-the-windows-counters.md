# UX-1787: sharing processes race on the window's counters

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker on `5abfc2df` (`UX-1747`), 2026-12-05 (`/mnt/project-files/steward-breaker-2026-12-04/brk1747/REPORT.md`), pre-existing P3 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_copied_window_is_taken_once_and_shared_for_free.py` (`test_sharing_processes_opening_at_once_lose_no_count`)

## Motivation

Processes sharing one address space increment the window's counters without atomics, so concurrent openers lose counts: `selfrace` reads relative 7 of 8 in 3 of 300 runs (9 of 300 elsewhere), in every build and on main.

## Decomposition

surfaces: `tools/native_trace/hook.c` (`forked_unowned` and what it calls)
guards: none
gap: the window's counters are plain increments shared by concurrent processes
track: judgement

## Required Fix

Concurrent sharing openers' counts add up exactly.

## Out of Scope

Lost paths in the arena itself, if any.

## Acceptance Test

`selfrace "vm 1"` reads relative 8 of 8 in 300 of 300 runs. Mutation: one increment made plain again (red).

## Outcome (round 197, 2026-12-05) — 🟢 Done

**Premise:** held. The breaker's `selfrace "vm 1"` (`brk1747/run.sh`, 300 runs) reads relative 7 of 8 in 4 of 300 on
`d571f2aa`. `UX-1788`'s ffvv guard met it twice in one run (relative 5 of 7) in 1 of 2400 runs under load.

### After

```text
selfrace "vm 1", brk1747/run.sh, 300 runs                       relative 8 in 300 of 300 (d571f2aa: 296)
ffvv, page build, 6 x 400 at once                               (1, 6) in 1 of 2400 (d571f2aa: 14 of 2400)
selfrace (four CLONE_VM children, 2000 opens each), 3 builds    relative 8001 of 8001
```

The three counters are incremented by one atomic add (`COUNT`), relaxed: a record reads them once, as before.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| C1 | `COUNT` a plain increment | `test_sharing_processes_opening_at_once_lose_no_count`, 3 builds (7352-7758 of 8001) |

### Deviation from the Required Fix

None. The arena's own insert is still unlocked (Out of Scope); ffvv's one remaining (1, 6) may be it.

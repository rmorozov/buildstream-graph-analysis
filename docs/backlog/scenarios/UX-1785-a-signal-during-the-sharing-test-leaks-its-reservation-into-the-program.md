# UX-1785: a signal during the sharing test leaks its reservation into the program

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker on `5abfc2df` (`UX-1747`), 2026-12-05 (`/mnt/project-files/steward-breaker-2026-12-04/brk1747/REPORT.md`), item 6 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_sharing_test_reads_nothing_other_threads_change.py::test_a_child_killed_inside_the_hook_leaves_nothing_mapped`

## Motivation

A `CLONE_VM` child killed between `5abfc2df`'s reservation and its unmap leaves 64 GiB mapped in the program's address space: `killleak 1 c1` leaks in 3 of 6 runs.

## Decomposition

surfaces: `tools/native_trace/hook.c` (`forked_unowned` and what it calls)
guards: none
gap: the test maps into a space it may never get to unmap
track: judgement

## Required Fix

A process killed inside the hook leaves nothing mapped in the memory it shared.

## Out of Scope

`g_in_hook` left set by such a kill (`UX-1786`).

## Acceptance Test

`killleak 12 c1` leaves the mapped size unchanged. Mutation: `5abfc2df`'s test restored (red).

## Outcome (round 197, 2026-12-05) — 🟢 Done

**Premise:** held. `killleak` (12 kills), `pid-only-no-kcmp`, `5abfc2df`: red.

### The gap, measured

```text
`killleak` (12 kills), `pid-only-no-kcmp`, `5abfc2df`: red
```

The regression came with `5abfc2df`'s `statm` test, which `UX-1747`'s later commits replace.

### After

```text
the program's mapped size grows by under a GiB
100 runs, 6 at a time, of the test file and the address-space guard: 100 x "15 passed"
```

Whether a process takes the window now reads the owner's WIPEONFORK page, `kcmp`, or else its own parent chain:
nothing another thread changes, and nothing mapped (`UX-1747`).

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | `5abfc2df`'s `hook.c` restored | this row's guard, as measured above |

### Deviation from the Required Fix

None.

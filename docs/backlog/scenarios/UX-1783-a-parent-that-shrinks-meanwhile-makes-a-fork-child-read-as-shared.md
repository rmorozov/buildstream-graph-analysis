# UX-1783: a parent that shrinks meanwhile makes a fork child read as shared

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker on `5abfc2df` (`UX-1747`), 2026-12-05 (`/mnt/project-files/steward-breaker-2026-12-04/brk1747/REPORT.md`), item 4 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_sharing_test_reads_nothing_other_threads_change.py::test_a_fork_child_beside_a_changing_parent_takes_its_window`

## Motivation

A fork child reads "shared" under `5abfc2df` when its parent's address space shrinks by 32 GiB or more between the two reads, including through a `CLONE_VM` sibling's own unmap. It never takes its window and one relative open is lost. `race fork` fails 24 of 100 runs and `selfrace "fork 50"` 53 of 200, in both no-kcmp builds; `5abfc2df^` 0 of 100.

## Decomposition

surfaces: `tools/native_trace/hook.c` (`forked_unowned` and what it calls)
guards: none
gap: a fork child's answer reads its parent's size, which the parent's threads change
track: judgement

## Required Fix

A fork child takes its window whatever its parent's threads map or unmap.

## Out of Scope

A build with neither the page nor `kcmp`, where a fork child folds as on main.

## Acceptance Test

`race fork` and `selfrace "fork 50"` read two identities in 100 of 100 runs in `page-no-kcmp`. Mutation: `5abfc2df`'s test restored (red).

## Outcome (round 197, 2026-12-05) — 🟢 Done

**Premise:** held. `forkbesidespin`, `page-no-kcmp`, `5abfc2df`: red three runs of three (`race fork` here: relative 4 of 5 in 28 of 100).

### The gap, measured

```text
`forkbesidespin`, `page-no-kcmp`, `5abfc2df`: red three runs of three (`race fork` here: relative 4 of 5 in 28 of 100)
```

The regression came with `5abfc2df`'s `statm` test, which `UX-1747`'s later commits replace.

### After

```text
relative 5 and 55 in every run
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

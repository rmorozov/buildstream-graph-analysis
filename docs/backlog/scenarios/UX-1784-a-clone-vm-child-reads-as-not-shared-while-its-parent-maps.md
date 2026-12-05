# UX-1784: a CLONE_VM child reads as not shared while its parent maps

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker on `5abfc2df` (`UX-1747`), 2026-12-05 (`/mnt/project-files/steward-breaker-2026-12-04/brk1747/REPORT.md`), item 5 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_sharing_test_reads_nothing_other_threads_change.py::test_a_clone_vm_child_beside_a_mapping_thread_never_takes_the_window`

## Motivation

A `CLONE_VM` child reads "not shared" under `5abfc2df` when a parent thread maps 64 GiB meanwhile, or its siblings run the same test. It then takes the window. `race vmclone` fails 97 of 200 runs and `selfrace "vm 1"` 114 of 300; `3f7d8dca` failed every run.

## Decomposition

surfaces: `tools/native_trace/hook.c` (`forked_unowned` and what it calls)
guards: none
gap: a sharing child's answer reads a size its parent's threads change
track: judgement

## Required Fix

No `CLONE_VM` child takes the window, whatever its parent's threads map.

## Out of Scope

The shared counters' own race (`UX-1787`).

## Acceptance Test

`race vmclone` and `selfrace "vm 1"` read one identity in 100 of 100 runs without `kcmp`. Mutation: `5abfc2df`'s test restored (red).

## Outcome (round 197, 2026-12-05) — 🟢 Done

**Premise:** held. `clonebesidespin` and `twoclones`, `pid-only-no-kcmp`, `5abfc2df`: red.

### The gap, measured

```text
`clonebesidespin` and `twoclones`, `pid-only-no-kcmp`, `5abfc2df`: red
```

The regression came with `5abfc2df`'s `statm` test, which `UX-1747`'s later commits replace.

### After

```text
every run one identity, in both no-kcmp builds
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

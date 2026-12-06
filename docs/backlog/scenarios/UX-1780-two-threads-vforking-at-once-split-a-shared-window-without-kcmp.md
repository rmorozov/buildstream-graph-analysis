# UX-1780: two threads vforking at once split a shared window without kcmp

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker on `5abfc2df` (`UX-1747`), 2026-12-05 (`/mnt/project-files/steward-breaker-2026-12-04/brk1747/REPORT.md`), item 1 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_sharing_test_reads_nothing_other_threads_change.py::test_children_sharing_one_window_never_split_it`

## Motivation

Without `kcmp`, `5abfc2df` reads the parent's `statm` around a 64 GiB reservation. Two threads each vfork a child, and one child's reservation lands between the other's unmap and second read. That child reads "not shared" and takes the window. `selfrace "V 1"` (`pid-only-no-kcmp`) reads 3 identities, relative 5-7 of 8, in 91 of 200 runs (119 of 300); `5abfc2df^` 0 of 500, the kcmp builds 0 of 200.

## Decomposition

surfaces: `tools/native_trace/hook.c` (`forked_unowned` and what it calls)
guards: none
gap: a sharing test reads a size every sharing thread changes
track: judgement

## Required Fix

No process sharing the owner's memory takes the window, however many of them run the test at once.

## Out of Scope

The shared counters' own race (`UX-1787`).

## Acceptance Test

`selfrace "V 1"` reads one identity in 100 of 100 runs without `kcmp`. Mutation: `5abfc2df`'s test restored (red).

## Outcome (round 197, 2026-12-05) — 🟢 Done

**Premise:** held. the `twovforks` and `twoclones` cases, 20 runs each per test, `pid-only-no-kcmp`: red on `5abfc2df`.

### The gap, measured

```text
the `twovforks` and `twoclones` cases, 20 runs each per test, `pid-only-no-kcmp`: red on `5abfc2df`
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

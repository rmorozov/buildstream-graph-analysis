# UX-1782: under a tight address-space limit a vfork child takes a fork child's window

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker on `5abfc2df` (`UX-1747`), 2026-12-05 (`/mnt/project-files/steward-breaker-2026-12-04/brk1747/REPORT.md`), item 3 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_fork_childs_own_opens_count_beside_its_parents.py::test_a_fork_child_that_vforks_first_keeps_its_own_opens_under_an_address_space_limit`

## Motivation

Under `RLIMIT_AS` below about 1 GiB the reservation fails, `5abfc2df`'s test answers -1, and `page-no-kcmp` reads -1 as "not shared". A vfork child of an unowned fork child then takes the fork child's window, so the fork child's own opens land under the vfork child's pid. The test file's `vforked` case under `ulimit -v 900000` fails 10 of 10 runs; `5abfc2df^` 0 of 10.

## Decomposition

surfaces: `tools/native_trace/hook.c` (`forked_unowned` and what it calls)
guards: none
gap: an answer that gives up under a limit lets a sharing child take the window
track: judgement

## Required Fix

The answer does not depend on how much address space is left.

## Out of Scope

A limit too small for the hook's own page.

## Acceptance Test

The vfork-first case under `RLIMIT_AS` 900 MB keeps the fork child's 2 opens under its pid, in every build. Mutation: `5abfc2df`'s test restored (red).

## Outcome (round 197, 2026-12-05) — 🟢 Done

**Premise:** held. under `RLIMIT_AS` 900 MB, `5abfc2df`: red in both no-kcmp builds, three runs of three.

### The gap, measured

```text
under `RLIMIT_AS` 900 MB, `5abfc2df`: red in both no-kcmp builds, three runs of three
```

The regression came with `5abfc2df`'s `statm` test, which `UX-1747`'s later commits replace.

### After

```text
the fork child keeps its 2 opens in the page, pid-only and page-no-kcmp builds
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

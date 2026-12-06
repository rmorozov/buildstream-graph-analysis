# UX-1781: the sharing test's reservation spends the program's address-space limit

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker on `5abfc2df` (`UX-1747`), 2026-12-05 (`/mnt/project-files/steward-breaker-2026-12-04/brk1747/REPORT.md`), item 2 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_sharing_test_reads_nothing_other_threads_change.py::test_the_test_spends_none_of_the_programs_address_space`

## Motivation

`5abfc2df`'s 64 GiB reservation, halving to 1 GiB under `RLIMIT_AS`, is made in the address space the program shares. A parent thread's own 1 GiB malloc then returns NULL: `enomem 200 1024 c1` under `ulimit -v 3000000` fails 294 mallocs in 18 of 20 runs; `5abfc2df^` 0 of 20.

## Decomposition

surfaces: `tools/native_trace/hook.c` (`forked_unowned` and what it calls)
guards: none
gap: the hook takes address space from the program it traces
track: judgement

## Required Fix

The hook's test maps nothing the program could have used.

## Out of Scope

The hook's own one-page mark.

## Acceptance Test

`enomem 200 1024 c1` under `ulimit -v 3000000` fails no malloc, in every build. Mutation: `5abfc2df`'s test restored (red).

## Outcome (round 197, 2026-12-05) — 🟢 Done

**Premise:** held. `enomem` under a 3 GB limit, `pid-only-no-kcmp` on `5abfc2df`: failed=4 of 31132, 6 of 5914, 12 of 2964.

### The gap, measured

```text
`enomem` under a 3 GB limit, `pid-only-no-kcmp` on `5abfc2df`: failed=4 of 31132, 6 of 5914, 12 of 2964
```

The regression came with `5abfc2df`'s `statm` test, which `UX-1747`'s later commits replace.

### After

```text
failed=0 in every run, in both no-kcmp builds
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

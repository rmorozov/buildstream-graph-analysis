# UX-1747: without kcmp, a vfork child can read its caller before it waits and take its window

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the merge steward, `test (3.12)` on PR 384 at `d93055dc` (`test_a_vfork_child_leaves_a_threaded_parents_window_alone[pid-only-no-kcmp]`, processes 2), 2026-12-05 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_fork_childs_own_opens_count_beside_its_parents.py::test_a_child_sharing_a_running_parents_memory_records_into_its_window`

## Motivation

Without `kcmp`, `UX-1613` read a child as sharing its parent's memory when a parent thread sat in state D with the
child in its `children`. The kernel wakes a vfork child before its caller sleeps, so the child's first open can
find the caller still running. It then takes the window its parent's threads are writing. The steward measured 7
of 30 runs red alone at `3f7d8dca`, and 2 of 30 on the integrated tree. Here it was 5 of 40 (`mtvfork`,
`pid-only-no-kcmp`). The same test also misread a fork child as shared while its caller vforked a second child
(the steward's re-pass, 677-730 of 901), and it scanned every parent thread.

## Decomposition

surfaces: `tools/native_trace/hook.c` (`shares_parents_memory`)
guards: `test_a_fork_childs_own_opens_count_beside_its_parents.py`
gap: a thread state stands in for a shared address space, and the state lags the vfork
track: judgement (what a kcmp-less process can read of its parent's address space, without ptrace rights)

## Required Fix

Without `kcmp`, the answer reads the address space itself, never a thread's state, and so it holds at any moment of
the vfork.

## Out of Scope

A `/proc` from another pid namespace (`UX-1744`'s draft). A parent whose address-space limit is under 1 GiB.

## Acceptance Test

A `CLONE_VM` child whose parent waits in S records into the parent's window, in every build. `mtvfork` holds over
100 runs. Mutation: the answer pinned to "not shared" (red).

## Outcome (round 197, 2026-12-05) — 🟢 Done

**Premise:** held. The guard on the frozen head failed 5 of 40 runs in `pid-only-no-kcmp`. A `CLONE_VM` child,
whose parent waits in S rather than D, reds on every run.

### The gap, measured

```text
loop.py <build> 40 mtvfork (the guard's program, 40 runs, hook at 3f7d8dca)
page-no-kcmp bad 0 of 40
pid-only-no-kcmp bad 5 of 40
pytest -k "running and pid-only-no-kcmp", hook at 3f7d8dca, five times: 1 failed (each)
```

The page build never asks while its page is intact, so only the pid-only build without `kcmp` shows it. The vfork
child's first open found its caller not yet in D.

### After

```text
loop.py <build> 150 mtvfork:  page-no-kcmp bad 0 of 150; pid-only-no-kcmp bad 0 of 150
100 runs, 8 at a time, of -k "(threaded_parents or running_parents) and no-kcmp": 100 x "4 passed"
brk380b run.py nokcmp prog4 forkthenvforkexec 300: expect 901 relative 901 (page and pid-only; was 677-730)
prlimit --as=3000000000: 301 of 301; --as=600000000: unknown, so main's fold (relative 4 of 301)
```

Without `kcmp`, the child reserves 64 GiB of `PROT_NONE` address space. It reads the parent's `statm` size,
unmaps the reservation, and reads the size again. The size drops by the reservation only when the two processes
share one address space. A parent thread's own mapping meanwhile is two orders smaller (a glibc arena is 64 MiB),
and no thread state takes part. Under `RLIMIT_AS` the reservation halves, down to 1 GiB and no further; below
that the answer is unknown. The cost is two `/proc` reads per question, whatever the parent's thread count. The
draft's `UX-1743` (a fork child misread as shared) and `UX-1745` (the thread scan's cost) are gone with the scan.

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| D0 | `3f7d8dca`'s D-state scan restored | the `CLONE_VM` child (`pid-only-no-kcmp`), 1, five runs of five |
| D1 | the answer pinned to "not shared" | the `CLONE_VM` child, both threaded-parent cases, the worker's vfork, 5 |
| D2 | the answer pinned to "shared" | every fork child in the two no-kcmp builds, 12 |
| D3 | no unmap between the two reads | as D1, 5 |

### Deviation from the Required Fix

None.

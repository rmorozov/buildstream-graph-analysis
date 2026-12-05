# UX-1747: without kcmp, a vfork child can read its caller before it waits and take its window

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the merge steward, `test (3.12)` on PR 384 at `d93055dc` (`test_a_vfork_child_leaves_a_threaded_parents_window_alone[pid-only-no-kcmp]`, processes 2), 2026-12-05 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_fork_childs_own_opens_count_beside_its_parents.py` (`running_parents`, `they_share`, `address_space`)

## Motivation

Without `kcmp`, `UX-1613` read a child as sharing its parent's memory when a parent thread sat in state D with the
child in its `children`. The kernel wakes a vfork child before its caller sleeps, so the child's first open can
find the caller still running. It then takes the window its parent's threads are writing. The steward measured 7
of 30 runs red alone at `3f7d8dca`, and 2 of 30 on the integrated tree. Here it was 5 of 40 (`mtvfork`,
`pid-only-no-kcmp`). The same test also misread a fork child as shared while its caller vforked a second child
(the steward's re-pass, 677-730 of 901), and it scanned every parent thread. A first repair, reading the parent's
`statm` around a 64 GiB reservation (`5abfc2df`), read state other threads change: the steward's breaker took it
apart four ways (two vforking threads 91 of 200, a program's own 1 GiB malloc NULL under `ulimit -v 3000000`).

## Decomposition

surfaces: `tools/native_trace/hook.c` (`forked_unowned`, `own_window`, the constructor)
guards: `test_a_fork_childs_own_opens_count_beside_its_parents.py`
gap: a thread state, then a global size, stands in for a shared address space
track: judgement (what a process can know of its own address space from facts no other thread changes)

## Required Fix

Whether a process takes the window rests only on facts no other thread or process changes meanwhile, and so holds
at any moment of a vfork, on any kernel the hook supports, under any address-space limit.

## Out of Scope

A `/proc` from another pid namespace (`UX-1744`'s draft). The shared counters' own race (the steward's P3).

## Acceptance Test

A `CLONE_VM` child whose parent waits in S, and a vfork child's vfork child, record into the one window; a fork
child that vforks first keeps its own opens under `RLIMIT_AS` 900 MB. Mutation: the parent chain not read (red).

## Outcome (round 197, 2026-12-05) — 🟢 Done

**Premise:** held. `3f7d8dca`'s D-state scan failed 5 of 40 runs (`mtvfork`, `pid-only-no-kcmp`), and a
`CLONE_VM` child of a parent in S reds every run; `5abfc2df`'s `statm` test failed the steward's breaker on
`brk1747/` items 1-6 and reds the address-space guard every run in both no-kcmp builds.

### The gap, measured

```text
loop.py pid-only-no-kcmp 40 mtvfork, hook at 3f7d8dca:            bad 5 of 40
pytest -k "address_space", hook at 5abfc2df (no-kcmp builds), x3:  2 failed, 2 passed (each)
brk1747 selfrace "V 1", hook at 5abfc2df pid-only-no-kcmp:          91 of 200 runs with 3 identities
```

### After

```text
brk1747 run.sh selfrace "V 1" / "vm 1" / "fork 50", race fork / vmclone, 200 runs, page and pid-only:
  every shared opener under 1 identity; fork 2 identities, 52 + 3 and 2 + 3 (2-4 runs of 200 read 7 of 8: P3)
brk1747 enomem 200 1024 c1 under ulimit -v 3000000, 5 runs x 3 builds:  failed=0
the test file under ulimit -v 900000, 3 runs:                            45 passed
brk380b prog4 forkthenvforkexec 300 under nokcmp.c:                      901 of 901, both builds
loop.py page / pid-only 150 mtvfork:                                     bad 0 of 150 (each)
100 runs, 8 at a time, of the five sharing guards in both builds:        100 x "8 passed"
brk1747 cost 20000 c1 (ns/open in a vfork child): page 1092-1387, pid-only 1516-1749, no hook 615
```

A fork child's copy is told by the page the owner marked: WIPEONFORK where it exists, otherwise a `MADV_DONTFORK`
page (Linux 2.6.16) that `mincore` finds absent. A copy is always taken. Otherwise a process that is not the owner
takes the window only when the owner is not among its ancestors (`getppid`, then `/proc/<pid>/stat`). A vfork or
`CLONE_VM` child's ancestors include its owner, and stay put while it runs; a fork child that a vfork child took
over from finds that child gone from its chain and takes the window back. `kcmp` is gone: no case read differently
without it. The pid-only build now tells a fork child apart too, so the no-kcmp builds left the test matrix.

### Mutations verified red and reverted (5)

| # | mutation | reddened |
|---|---|---|
| E1 | the owner never found among the ancestors | `CLONE_VM`, threaded vfork, worker vfork, both builds, 6 |
| E2 | the `DONTFORK` page ignored | every fork-child case in `pid-only`, 7 |
| E3 | no take-back: only a copy is taken | the vfork-first child, both tails and the limit, both builds, 6 |
| E4 | `errno` not restored after the take | the failed write of the copy, both builds, 2 |
| E5 | the parent alone, not the chain | the vfork child's vfork child, both builds, 2 |

`kcmp` ignored (the mutation before its removal) reddened nothing, which is why it went.

### Deviation from the Required Fix

None.

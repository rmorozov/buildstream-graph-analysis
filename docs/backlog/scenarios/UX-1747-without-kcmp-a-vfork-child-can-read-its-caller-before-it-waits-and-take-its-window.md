# UX-1747: without kcmp, a vfork child can read its caller before it waits and take its window

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the merge steward, `test (3.12)` on PR 384 at `d93055dc` (`test_a_vfork_child_leaves_a_threaded_parents_window_alone[pid-only-no-kcmp]`, processes 2), 2026-12-05 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_fork_childs_own_opens_count_beside_its_parents.py` (the `sharing` fixture's cases, `address_space`, `pid_1`, `early`)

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

surfaces: `tools/native_trace/hook.c` (`forked_unowned`, `owner_shares_my_memory`)
guards: `test_a_fork_childs_own_opens_count_beside_its_parents.py`
gap: a thread state, then a global size, stands in for a shared address space
track: judgement (what a process can know of its own address space from facts no other thread changes)

## Required Fix

Whether a process takes the window rests only on facts no other thread or process changes meanwhile, and so holds
at any moment of a vfork, under any address-space limit. Where nothing can tell, it folds as main does: never a
take of a window it may share.

## Out of Scope

A `/proc` from another pid namespace (`UX-1744`'s draft). The shared counters' own race (the steward's P3).

## Acceptance Test

A `CLONE_VM` child whose parent waits in S, a vfork child's vfork child, a `CLONE_PARENT` child and pid 1's vfork
child record into the one window in every build; a fork child that vforks first keeps its own opens under
`RLIMIT_AS` 900 MB. Mutation: the parent chain not read (red).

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
brk1747 run.sh selfrace "V 1" / "vm 1", race vmclone, 200 runs, all four builds:  every run 1 identity
brk1747 selfrace "fork 50", race fork: 2 identities (52 + 3, 2 + 3) in page, pid-only, page-no-kcmp;
  1 in pid-only-no-kcmp (main's fold). 1-7 runs of 200 read 7 of 8: the shared counters' race (P3)
brk1747 enomem 200 1024 c1 under ulimit -v 3000000, 3 runs x 3 builds:  failed=0
brk1747 cost 20000 c1 (ns/open in a vfork child): page 975-1047, page-no-kcmp 1117-1771, no hook 785
```

A fork child's copy is told by the WIPEONFORK page its owner marked, and is always taken. Otherwise a process that
is not the owner asks whether the owner may still run in its address space: `kcmp(KCMP_VM)` where it answers.
Without it the answer is yes, unless the owner is gone (`kill(pid, 0)` reads ESRCH) or is this process's own
child (`waitid` with `WNOWAIT`): a vfork child that took the window, then exec'd or left. No `/proc`, no ancestry.
A failed match never reads as separate memory. With neither the page nor `kcmp`, a fork child folds as on main.
Codex sank three fallbacks on the way: a `MADV_DONTFORK` page (a fork child's `mmap` reuses its address), and a
parent chain that missed pid 1, a `CLONE_PARENT` child and a `CLONE_VM` grandchild under a reaper.

```text
both hook test files, 200 runs, 6 at a time:  200 x "68 passed"
```

A vfork parent wakes before its exec'ing child leaves the shared memory, so with `kcmp` an open it makes before
reaping that child can count under the child's pid (1 of 100 runs); the `early` case asserts the total.

### Mutations verified red and reverted (6)

| # | mutation | reddened |
|---|---|---|
| G0 | `124e727f`'s parent-chain fallback | the `CLONE_VM` grandchild under a reaper, both no-kcmp builds, 2 |
| G1 | `kcmp` ignored | every fork-child case in `pid-only`, 8 |
| G2 | no "owner gone" | the vfork-first child (exit, exec, limit) in `page-no-kcmp`, 3 |
| G3 | no "owner is my child" | the vfork-first child that opens before reaping (`page-no-kcmp`), 1 |
| G4 | the fallback answers "separate" | every sharing case without `kcmp`, and pid 1's, 19 |
| G5 | `errno` not restored after the take | the failed write of the copy, three builds, 3 |

### Deviation from the Required Fix

None.

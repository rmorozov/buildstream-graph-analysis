# UX-1788: a sharing child asks the kernel inside the hook, and a fork child's vfork children take its window

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker on `90910b1f` (`UX-1747`), 2026-12-05 (`/mnt/project-files/steward-breaker-2026-12-04/brk380c/REPORT.md`), items 1-3, 5-7 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_copied_window_is_taken_once_and_shared_for_free.py`

## Motivation

`90910b1f` asks `getpid`, then `kcmp` (or `kill` and `waitid`), on every open of every process, under the
`g_in_hook` a vfork or `CLONE_VM` child shares with its creator. Measured against main `bc0a6583`, runs failed:

```text
1 High  a sharing child killed inside the hook silences its creator   killvfork  page 34/100 (2), page-no-kcmp 48/100 (11)
2 Med   F's own opens count under its vfork child V                     vthr       page 30/30, pid-only 30/30 (0/30)
3 Med   two vfork children of a fresh fork child both take its window   ffvv       page 83/100 (0)
5 Low   a CLONE_VM|CLONE_NEWPID child reads ESRCH as "owner gone"       nsvm       20/20 all builds (0)
6 Low   a recycled pid reads as a live owner in the no-kcmp fallback    reuse      20/20 (0)
7 Low   a getpid per open; kcmp (or kill+waitid) per open in a sharer   costcmp    owner page 726 vs 645 ns
```

## Decomposition

surfaces: `tools/native_trace/hook.c` (`own_window` and what it calls, the open wrappers, `_exit`)
guards: `tests/unit/test_a_copied_window_is_taken_once_and_shared_for_free.py`
gap: a take decided per open by syscalls, under a guard a sharing child shares, with no single taker
track: judgement

## Required Fix

In the page's build an open in a window already taken makes no syscall; one process takes a copied window; a process
sharing its parent's memory takes it under the parent's identity.

## Out of Scope

What a take cannot tell without `kcmp` or the page (`UX-1789`); a kill inside the hook's own work (`UX-1786`).

## Acceptance Test

A process that a seccomp filter kills on any syscall but the open's own records into a taken window; `vthr` counts
F's opens under F; `ffvv` keeps one window for F's children. Mutation: `90910b1f`'s `hook.c` restored (red).

## Outcome (round 197, 2026-12-05) — 🟢 Done

**Premise:** held. The breaker's repros, rebuilt with `brk380c/build.sh`, red on `90910b1f` as the table above says.

### The design

The window is installed, never taken (the architect's design A, `hook-take-architecture/architecture-review.md`).
A window is a struct whose pid and img are fixed when it is installed; the WIPEONFORK page holds a pointer to it, so
a fork's copy reads NULL. A fork child's first open maps a fresh window, labels it with its parent's pid where kcmp
says it shares its parent's memory and its own otherwise (`UX-1789`), installs it by one CAS (a loser unmaps its own),
and writes the copy it inherited, storing nothing in it. Only an owner empties its window, at exec or `_exit`; a
leaver writes it, storing nothing, only on proof its owner left (the owner's own mark as it flushes, a fork child of
the `fork` wrapper, ESRCH, a zombie with no thread, kcmp 1); the reader folds the second write by max. No one waits. An open in an installed window reads one word; the pid-only build keeps a `getpid`.

### After, runs failed (main `bc0a6583` in brackets)

```text
killvfork 1 (#1)    page 0/100 (2)   pid-only 2/100 (42)   page-no-kcmp 0/100 (1)   pid-only-no-kcmp 1/100 (82)
ffvv (#3)           page 100 runs: 2 identities (P, F), relative 8 in 98, 7 in 2 (UX-1787) (main 97/3)
costcmp (#7)        owner page 714 vs 755 ns; vfork child page 653 vs 678; pid-only-no-kcmp child 741 vs 5902
killvfork residue   a kill inside record_open itself, as on main: UX-1786
```

### Mutations verified red and reverted (22)

| # | mutation | reddened |
|---|---|---|
| A1 | `90910b1f`'s `hook.c` restored | all 8 no-syscall cases, `vthr` and `ffvv` in the page's builds |
| A2 | a `getpid` in `place_window`'s page path | all 8 no-syscall cases |
| A3 | `fresh_identity` returns its own pid where it shares its parent's memory | `vthr`, vforks-first, `dkcmp`, the walk |
| A5 | no write by a leaver whose owner left its memory | the hand-back, `vexec`, `cloneret`, refused install, the walk |
| A9 | no write of the copy at install | the daemon case (glibc's internal `_exit`), 3 builds; the walk, pid-only |
| M1 | the install CAS a plain store | the seeded walk, page and pid-only |
| M2 | the install empties the copy in place (main's take) | the walk and 31 others |
| M3 | an install in flight waited for up to 1 s | the walk, page |
| B1 | no kcmp answer read as the owner gone | the 50-spawn case, both no-kcmp builds |
| B2 | no retry through a live thread of a zombie leader | the `pthread_exit` leader case |
| B3 | `daemon` writes nothing before it forks | the daemon child case, page and pid-only |
| B4 | a snapshot sets `g_in_hook` | the killed-in-its-copy-write case, page and pid-only |
| B5 | the owner test ignores the pid namespace | the pid 1 sharer |
| B6 | the proof ignores the pid namespace | the host-pid sharer (a second block under F) |
| B7 | the owner never marks its window left | the hand-back to a `CLONE_VM` child, both no-kcmp builds |
| B9 | the `fork` wrapper marks no child | the walk, pid-only (seed 24: G, kcmp refused, lost its opens) |
| B10 | a failed exec keeps the mark | 50 vfork children after a failed exec, page |
| D1 | the owner's leave flushes with nothing pending | the parts of three failed execs, page and pid-only |
| D2 | an unread namespace is ownership | the hidden `/proc` sharer, host and pid 1 |
| D3 | an unconfirmed owner writes nothing | the chrooted owner; the hidden pid 1 sharer |
| D4 | an unread namespace lets a pid prove | the hidden `/proc` sharer under a host-pid owner |
| E1 | the `fork` wrapper's `getpid` in an inert preload | a fork child under a getpid-killing filter (Codex) |

### Deviation from the Required Fix

`test_a_fork_child_that_vforks_first_keeps_its_own_opens` now counts the vfork child's `c1` under the fork child it
shares memory with (`[1, 3]`), or under its own pid without `kcmp` (`[1, 1, 2]`); it asked the fork child for 2.
Codex on `8a3fe214`: the new guards now probe `kcmp` at run time, and pass with it denied by seccomp (EPERM, ENOSYS).
Codex on `0e72451f`: a `CLONE_VM` child that took the window and returned from its callback, past `_exit`, left it
owned; the next exec writes an owned window whose owner is gone (`kill` ESRCH). Its guard reds with that removed.
Looped after it: 100, 100 and 200 copies of the four files, 9499 + 9500 + 19000 passed, one red unread.
Codex, five rounds on the latch (`55988d84`..`35e0344a`), and the breaker on `f6b0dc76` (`brk380d`: a take left by
siglongjmp, or kcmp denied, hung every sharer 20/20) shaped a take latch; its items 5 and 6 joined `UX-1789`.
The breaker on `714009cf` caught up (`brk380e`) and `10f02396`'s answer to it, read by the architect: a take that
empties shared memory in place either waits on a holder that can stop at any instruction, or breaks its lock and lets
two actors in; it does not converge. `10f02396` was dropped for design A. Its guard is the seeded walk
(`test_every_open_lands_in_the_window_its_memory_installed.py`: P, F, F's threads, V, a `CLONE_VM` child and G, a
kill, siglongjmp, exec, 1.5 s stop or kcmp EPERM at an install syscall, 20 seeds a build): red on main (16 of 40
seeds), on `10f02396` (9) and on `714009cf` (12); green here. The take's nine wait and release cases are retired.
brk380e on this head: F1 c2 and 1000 u under F 80/80, F2 0 ms, F3 vlate r 0.9-1.3 0 of 280 lost, F4 0-4 ms; `ffvv 2`
corrupt blocks in 51 of 100 runs against main's 62, every count whole: `UX-1749`. A child that opens nothing writes
no copy; one whose `mmap` is refused folds into the copy, as main does. Against the review, the installer still
writes the copy, storing nothing: glibc's `daemon()` leaves its parent by an internal `_exit` past the wrapper (A9).
The breaker on `a175e2ee` (`brk380f`): with kcmp refused, or a leader gone by `pthread_exit`, every vfork child's exec
rewrote the owner's window (Python 200 spawns 2.10 MB, main 0.10); no answer is now no proof (round 197's rule): 0.10,
every build. Proof is the owner's mark, set as it flushes and cleared by a failed exec, or a `fork` wrapper's child
(no atfork handler, UX-1550). `daemon` writes the parent's window before forking: r1 under P 20/20 at exit, `_exit`,
open (main loses `_exit`). A snapshot opens raw, leaving its creator's `g_in_hook` (r2 lost 19/20 before, 0/10), and
the window carries its pid namespace (nsone c2 lost 20/20 before, 0/5). Row 4 (`survivor`): c1 written 10/10 in
all three modes (main loses `_exit` and exec). RLIMIT_AS fold and fork-chain RSS stand. Codex and brk380g on
`60aedcad` (no High): an owner whose `/proc` went away wrote nothing; an unread namespace (one side) now never proves,
and an owner it cannot confirm writes a snapshot, emptying nothing (procflip, nsone2 HIDE: written 10/10, 5/5). A
leave with nothing pending reset the window (fe.sh: 36-129 of 3000 lost; now 1-2, main 0-2). UX-1920..1923 filed.

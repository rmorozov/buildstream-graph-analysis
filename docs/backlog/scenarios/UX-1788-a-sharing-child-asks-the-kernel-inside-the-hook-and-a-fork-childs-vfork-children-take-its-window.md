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

The take is decided once per memory, not per open. The page's word says whether the window is copied (a fork's
copy reads 0), owned, being taken, or left; a process compares-and-swaps it to take, so one process takes a copy.
The taker records under its parent's pid when `kcmp` says it shares its parent's memory, else under its own, as with
no answer: a shell's fork child forking again is commoner than a fork child's vfork child (`UX-1789`). An owner that execs or `_exit`s
writes its window and marks it left, so whoever still runs in that memory takes it as its own. An open in a taken
window reads one word; the pid-only build's `getpid` runs before the guard. No `/proc`, `kill` or `waitid`.

### After, runs failed (main `bc0a6583` in brackets)

```text
killvfork 1 (#1)    page 0/100 (2)   pid-only 2/100 (42)   page-no-kcmp 0/100 (1)   pid-only-no-kcmp 1/100 (82)
vthr (#2)           page, pid-only 30/30 F:5 P:1; page-no-kcmp F:1 V:4 P:1 (UX-1789)
ffvv (#3)           page 100 runs: 2 identities (P, F), relative 8 in 98, 7 in 2 (UX-1787) (main 97/3)
nsvm seq|both (#5)  20/20 one identity, every build
reuse (#6)          F's c2 c3 under F, every build
leaderexit (#4)     one identity but pid-only: three (UX-1789)
costcmp (#7)        owner page 714 vs 755 ns; vfork child page 653 vs 678; pid-only-no-kcmp child 741 vs 5902
errno2 /dev/full    1234 and ENOENT kept, page and page-no-kcmp
```

`killvfork`'s residue is a kill inside `record_open` itself, the same on main: `UX-1786`.

```text
tests/unit/test_a_copied_window_is_taken_once_and_shared_for_free.py   18 passed
the 36 hook test files                                                  826 passed, 26 skipped
100 copies of it, the two sharing files and UX-1740's, 4 at a time: 9200 passed; 20 with kcmp denied: 1400
```

### Mutations verified red and reverted (6)

| # | mutation | reddened |
|---|---|---|
| A1 | `90910b1f`'s `hook.c` restored | all 8 no-syscall cases, `vthr` and `ffvv` in the page's builds |
| A2 | a `getpid` in `window_unsettled`'s page path | all 8 no-syscall cases |
| A3 | `taker_identity` returns its own pid where it shares its parent's memory | `vthr`, `ffvv` (page, pid-only), 8 vforks-first cases |
| A4 | no wait for a take in progress | `ffvv` (page, pid-only) |
| A5 | no hand-back at an owner's exec or `_exit` | the hand-back guard, 3 builds |
| A6 | the compare-and-swap a plain store | survived: `ffvv` loses a window in 2 of 300 runs then, in 0 of 200 with it |

### Deviation from the Required Fix

`test_a_fork_child_that_vforks_first_keeps_its_own_opens` now counts the vfork child's `c1` under the fork child it
shares memory with (`[1, 3]`), or under its own pid without `kcmp` (`[1, 1, 2]`); it asked the fork child for 2.
Codex on `8a3fe214`: the new guards now probe `kcmp` at run time, and pass with it denied by seccomp (EPERM, ENOSYS).
Codex on `0e72451f`: a `CLONE_VM` child that took the window and returned from its callback, past `_exit`, left it
owned; the next exec writes an owned window whose owner is gone (`kill` ESRCH). Its guard reds with that removed.
Looped after it: 100, 100 and 200 copies of the four files, 9499 + 9500 + 19000 passed, one red unread.
Codex on `55988d84`: a fork copied the pid-only latch held by a sharing child mid-take, and every open then paid
20,000 yields (5000 opens: 17964 ms). A wait bounded by yields, then by 100 ms, released live takers (ffvv red 3 in
100; Codex on `d571f2aa`: a taker paused in its flush empties the window taken over beside it, c2 lost in all three
builds here). The word now names its taker: every 100 ms a waiter releases it only when the taker cannot finish
(gone, a zombie, or in another memory by kcmp; without kcmp, only the pid-only build's fork copy). Mutations:
never-here reds the 400 ms slow flush (3 builds); no zombie check reds the killed taker (page-no-kcmp); always-here
reds the stalled take and the killed taker (4). Codex on `d8e0382d`: a word holding the pid hung a live process whose
taking thread was killed; it holds the taker's tid (red in all three builds holding the pid). Codex on `61b80438`: a
waiter in a chroot read no /proc as death; only kill's ESRCH and a zombie's stat do now (jailed slow take, 3 builds).
Codex on `35e0344a`: an exec wrote an owner's window only once the owner was reaped; a zombie owner counts as gone
too (`cloneretz`, red on page-no-kcmp without it).

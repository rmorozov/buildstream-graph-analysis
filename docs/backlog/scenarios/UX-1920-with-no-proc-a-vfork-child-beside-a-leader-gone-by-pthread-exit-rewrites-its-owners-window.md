# UX-1920: on a host without kcmp, a kept-out page or a readable /proc, the hook takes a child for its parent

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker on `#380` at `60aedcad` (`/mnt/project-files/steward-breaker-2026-12-04/brk380g/REPORT.md`), 2026-12-06, a regression against main | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `hook` · lost-data, `hook` · wrong-element, `hook` · wrong-figure, `hook` · slow

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

With `/proc` unreadable `proc_state` reads 0, so a zombie leader is never retried through a live thread; kcmp's 1
(a zombie has no memory) reads as another memory, and every vfork child that execs writes the owner's whole window.

```text
logsize.py HOOK allow unshare -m sh -c "mount -t tmpfs none /proc && exec zleader 2000 200"   head 17.77 MB, main 0.152 MB
```

## Joined in round 325

One cause: three facts tell a child from its owner, and where the host refuses two of them the hook guesses. No shipped build of the hook lacks them by itself; it takes a kernel before 4.14 or a sandbox that refuses `kcmp` and hides `/proc`. Two of the cases write some 100 times the log.

This row was "with no /proc, a vfork child beside a leader gone by pthread_exit rewrites its owner's window".

- [`UX-1742`](UX-1742-the-pid-only-hook-writes-end-for-a-pid-1-child-in-a-new-pid-namespace.md) the pid-only hook writes END for a pid-1 child in a new pid namespace. *Seen again: pid compared across pid namespaces in pid-only build.*
- [`UX-1789`](UX-1789-without-kcmp-or-the-page-a-take-cannot-tell-whose-memory-it-shares.md) without kcmp or the page, a take cannot tell whose memory it shares. *Seen again: without kcmp or page, cannot tell whose memory is shared.*
- [`UX-1921`](UX-1921-in-the-pid-only-build-with-kcmp-refused-a-raw-clone-fork-childs-opens-are-written-by-no-one.md) in the pid-only build with kcmp refused, a raw clone fork child's opens are written by no one. *Seen again: pid-only, kcmp refused: non-wrapper child folds into parent.*
- [`UX-1922`](UX-1922-an-atfork-child-handlers-open-settles-a-fork-child-into-its-parents-copy-before-the-wrapper-marks-it.md) an atfork child handler's open settles a fork child into its parent's copy before the wrapper marks it. *Seen again: pid-only, kcmp refused: non-wrapper child folds into parent.*
- [`UX-1923`](UX-1923-in-the-pid-only-build-a-daemon-child-records-under-its-parent-once-the-parent-is-gone.md) in the pid-only build a daemon child records under its parent once the parent is gone. *Seen again: pid-only, kcmp refused: non-wrapper child folds into parent.*
- [`UX-1924`](UX-1924-an-owner-whose-proc-went-unreadable-rewrites-its-whole-window-at-every-leave.md) an owner whose /proc went unreadable rewrites its whole window at every leave. *Seen again: unreadable pid namespace makes owner snapshot without emptying.*
- [`UX-1925`](UX-1925-a-pid-1-clone-vm-child-that-hides-proc-writes-its-owners-paths-a-second-time.md) a pid 1 CLONE_VM child that hides /proc writes its owner's paths a second time. *Seen again: unreadable pid namespace makes owner snapshot without emptying.*

## Decomposition

surfaces: `owner_memory` in `tools/native_trace/hook.c`
guards: the brk380g cell named below
gap: an owner with no `/proc` and a zombie leader; a real fork child with no `/proc`
track: judgement

## Required Fix

A leader gone by `pthread_exit` is told apart from another memory without `/proc`, or no answer is read as no proof.

## Out of Scope

The other brk380g rows; `UX-1789`'s labels.

## Acceptance Test

The `zleader` cell under a tmpfs `/proc` at main's size, 5/5. Mutation: the retry removed (red).

Each joined row's own case passes too, or has ended with a reason.

# UX-2434: a show descendant that hops or calls setsid escapes the session sweep, which has no wall bound

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 235 (lane F), breaker pass 2 on the Codex fix to UX-2354's teardown (r4995919087), 2026-12-21; reproduced on head and on 3443791ca | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3774; the guard is that row's

## Motivation

`ShowBeside._sweep` (tools/bst_show_beside.py) reads the show's session off /proc and SIGKILLs it in rounds until a
round finds no member. Two descendants leave no trace a /proc snapshot can catch:

1. A hopping chain (fork, parent exits, one live process at a time) reads `[leader]` before stop, so the first round
   is empty and the sweep returns; 5 of 6 runs left the chain advancing 0.3 s after `stop()` (head and base alike).
2. A member that calls `setsid` leaves the session; when it keeps the show's stdout, `_drain` never reaches EOF and
   `stop(True)` took 4.03 s against `GRACE_S + 2` = 4.0, the ready thread still alive after it returned.

3. Breaker pass 3: a member SIGKILL cannot retire (a thread held in ptrace exit-stop, or one in D state) stays live
   in every round, so `_sweep` runs all `SWEEPS` = 100 rounds: `stop(True)` 5.36 s at 3,141 processes in /proc
   (one scan 0.043 s), over the 4.0 s bound; 1.21 s at 142.
4. Breaker suspect (unreproduced, base code): a KeyboardInterrupt right after `with self._lock` or `with
   self._killing` acquires (`_end`, `kill`) leaves the lock held, and stop()'s restart deadlocks on it; the same
   window in Event.wait hung stop() 7 of 16 times under a frame-targeted interrupt storm (fixed there by polling).

None is buildbox-casd's shape (setpgrp, a stable pid), so the field case UX-2354 guards holds.

## Decomposition

surfaces: `tools/bst_show_beside.py` (`_sweep`, `_drain`, `stop`)
input classes: a hopping chain with SIGINT honoured or ignored; a setsid descendant with the show's stdio held or closed;
a member held in exit-stop at 3,000 processes
guards: one cell per class in `tests/unit/test_a_jobserver_arm_execs_bst_beside_its_show.py`

## Required Fix

Contain the show by something a descendant cannot leave: a cgroup when one is delegated (UX-2275's lab path), or
PR_SET_CHILD_SUBREAPER on the ready thread's process so orphans reparent to bga and stay visible. Either way
`stop(True)` keeps its bound when a descendant holds the pipe (close bga's read ends at the deadline), and the sweep
stops at a wall deadline rather than a round count.

## Out of Scope

The pid-identity rules the sweep already holds (UX-2354's teardown, the reuse cell).

## Acceptance Test

The three cells read: no descendant of the show alive after `stop()`, and `stop(True)` within `GRACE_S + 2` with the
pipe held and with an unretirable member. Or a pasted run showing a class cannot occur under bst.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3774`](UX-3774-a-signal-leaves-a-directory-a-mount-or-a-process-behind.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

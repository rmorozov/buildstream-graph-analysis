# UX-1821: a zombie holder is judged alive

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 202's UX-1665 track, an `_erase` draft that shifted the walk's random stream (seed 1009; /mnt/project-files/round-202-filings/seed1009/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

With 973fd4d6's product code unchanged and only the harness's random draws shifted, seed 1009 reaches a schedule
where a reaped-late holder is still judged alive:

```text
$ python3 -I run.py <seed1009>/tree 1009 1010      # README.txt; drawonly/ reproduces it with no count cut
1009 Violation: holder (6, '3013', 'pid:[4026532006]') judged alive; pid 3013 is a zombie
```

The harness at 973fd4d6 never draws that schedule, so no seed on main reds.

## Decomposition

surfaces: the holder liveness check in `tools/jobserver/audit.py` (`_gone_holders`, `_holder_is_gone`)
guards: the seed-1009 schedule as a scripted test
gap: a zombie's `/proc/<pid>` still exists until reaped
track: judgement - read `State: Z` as gone, or the harness's zombie model is wrong

## Required Fix

A holder whose process is a zombie is judged gone, or the harness shows it models a zombie the product never sees.

## Out of Scope

A pid reused by another process (`UX-1647`'s class).

## Acceptance Test

The seed-1009 schedule as a unit test: no `judged alive` Violation. Mutation: the zombie read back as alive (red).

## Decision

The architect's, 2026-12-11, on main a9a73860, v3 after breaker passes 1 and 2 (brk213: no High open). Prototype diffs: (/mnt/project-files/laneC-round-214/laneC-protoA-v3.diff, /mnt/project-files/laneC-round-214/laneC-protoBC-v3.diff).

```text
Route:     `_is_zombie` reads `/proc` only when `/proc/self` names `os.getpid()`; a stat gone since `kill(pid, 0)`
           answered is followed by a second kill: ESRCH is gone, anything else cannot tell (False), as today.
Rejected:  ENOENT alone (a /proc of another namespace or a hidepid mount hides a live pid, UX-1581); "the harness
           models it wrong" (traced: h.bst's invocation was reaped during the stat open's park); a start-time check
           (an invocation carries none).
Files:     tools/jobserver/audit.py (`_is_zombie` 657-664); tests/unit/test_a_holder_reaped_between_its_kill_and_its_stat_is_gone.py
           (new); tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py (`_SITES`: `_is_zombie` os.kill
           PAUSED; os.readlink, os.getpid exempt - the auditor's own identity, no actor moves it)
Size:      60 (14 product)
Guard:     the seed-1009 schedule (/mnt/project-files/round-202-filings/seed1009/drawonly, run.py 1009 1010) scripted on
           the harness: no `judged alive` Violation; /mnt/project-files/laneC-round-214/rep/zombie_ns.py + /mnt/project-files/laneC-round-214/rep/foreign_proc.py (root; skip without): vault 3,
           the live holder not refunded.
Mutation:  ENOENT read as alive: seed 1009 red; the /proc/self check dropped: foreign_proc vault 4 (both measured).
Class:     product (R4)
Invariant: a holder is judged gone only once the kernel, read through this process's own /proc, says it left.
           Walk: the harness's reap at every park, the stat open and the second kill included (reached, interleaved
           and faulted in the tier's seeds, brk213 pass 2).
Proof:     "has the holder left" -> the second kill's ESRCH after the stat; only the kernel changes it and a death is
           monotone; a pid reused in between answers alive (safe side, UX-1647).
Split:     track B, commit 1 of 2 (1821, 1822), parallel with track A; sonnet high.
Question:  none
```

## Attacks

The lane's two design passes are in UX-1832's `## Attacks` (brk213, 2026-12-11). This row's: pass 1 #9; each answered in the Decision above or filed.

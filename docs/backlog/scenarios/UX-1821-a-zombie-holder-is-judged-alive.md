# UX-1821: a zombie holder is judged alive

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 202's UX-1665 track, an `_erase` draft that shifted the walk's random stream (seed 1009; /mnt/project-files/round-202-filings/seed1009/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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

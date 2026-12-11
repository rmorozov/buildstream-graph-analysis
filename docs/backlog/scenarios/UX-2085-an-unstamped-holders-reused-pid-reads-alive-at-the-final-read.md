# UX-2085: an unstamped holder's reused pid reads alive at the final read

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1822` | **Found by:** breaker brk213 pass 1 #3 (`final_reuse.py unstamped`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

A holder with no `start` on its rows dies after the stop audit and its pid is reused before `_write_final`; the liveness read sees the new process and books the dead token as outstanding: `python3 -I /mnt/project-files/laneC-round-214/rep/final_reuse.py <tree> <dir> unstamped` reads balanced True, vault 3, outstanding 1, on main and with UX-1822's fix. A stamped key reads False (`_restarted`). UX-1647's class at the final row.

## Decomposition

surfaces: `_judged_at_read` in `tools/jobserver/audit.py`; the wrapper's `start` stamping
guards: unstamped reuse between the stop audit and the final read
gap: an unstamped key has no identity beyond its pid
track: judgement - read an unstamped outstanding holder as unvouched (None), or stamp every row

## Required Fix

A final row never reads balanced True on an outstanding holder whose identity it cannot check.

## Out of Scope

The audit's refund decision (UX-1647).

## Acceptance Test

`final_reuse.py unstamped` reads balanced None or False. Mutation: trust the unstamped pid again (red).

# UX-2084: a refused `closed` row splits the readers

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1834` | **Found by:** breaker brk213 pass 1 #11 (`misc.py enospc` on a 64 KiB tmpfs); the walk at seed 98 once UX-1828 drew one host key on two FIFOs (`readers_check` skips that key until this row lands) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

The broker closes a hold in its own tail whether or not its `closed` row lands (UX-1459). With the row refused (ENOSPC), the broker's tail reads open `[]` while a fresh `_HolderTail` and `summarize_jobserver_holds` read `[1]`: `unshare -m sh -c "mount -t tmpfs -o size=64k tmpfs /mnt/project-files/laneC-round-214/brk213/tiny && python3 -I /mnt/project-files/laneC-round-214/rep/misc.py <tree> /mnt/project-files/laneC-round-214/brk213/tiny enospc"`, on main and on the lane C prototype. The books stay conserved; the readers disagree.

## Decomposition

surfaces: `_close_group`, the audit's `closed` rows in `tools/jobserver/broker.py`; `_HolderTail.close`
guards: ENOSPC on each `closed` append
gap: a close the ledger never received is still a close in one reader
track: judgement

## Required Fix

A `closed` row that does not land leaves its holds open in the broker's tail too, retried at the next audit, or the final row names the unrecorded closes.

## Out of Scope

`leaked` rows (a refund already moved tokens: UX-1459's policy stands).

## Acceptance Test

`misc.py enospc`: the three readers keep one set open, or the final row reads unknown naming the lost close. Mutation: close in memory regardless again (red).

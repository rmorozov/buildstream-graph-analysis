# UX-1833: UX-1665's erased count returns to 0 once one acquire regrows the count

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1665` | **Found by:** the steward's deep breaker on PR 397 merged onto main `b05a49b2` (2026-12-06; pre-existing on main) (head only; main never fixed UX-1665) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`_erased` reads `max(landed, counted) - acquire_rows`: a tail read the count, a truncate erased the unread acquire and cut the count, and one later acquire regrows `landed` to 1 and parses 1 row, so erased reads 0 and the controller's final row says `balanced: False, unknown: null` with a dead holder's tokens missing. Real Pool and bga-token: 20/20 truncated and 20/20 unlinked; the walk reaches it at seed 4924 (labelled UX-1643) on head `15d1861b` (`/mnt/project-files/steward-breaker-2026-12-04/brk397/realcut.py`, finding 3).

## Decomposition

surfaces: `_HolderTail` in `tools/jobserver/audit.py`, the controller's final row
guards: regrow1 and noregrow, count truncated and unlinked; walk seed 4924
gap: a max is not a sum: the witness forgets an erasure once the count passes it again
track: judgement

## Required Fix

The tail keeps every erasure it has witnessed, so a regrown count cannot cancel it; the final row names `erased`.

## Out of Scope

An erasure no tail read (`UX-1820`).

## Acceptance Test

`realcut_cells.sh` regrow1 reads erased named 20/20; seed 4924 green. Mutation: the max form again (red).

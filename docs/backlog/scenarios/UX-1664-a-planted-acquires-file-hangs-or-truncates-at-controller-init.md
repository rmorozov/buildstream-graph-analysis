# UX-1664: a planted acquires file hangs or truncates at controller init

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's deep breaker on e685ac37 (`plant.py`, `plant_ledger.py`, /mnt/project-files/steward-breaker-2026-12-04/brkc3/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`PoolController.__init__` (`tools/jobserver/controller.py`) opens `ledger + ".acquires"` with `open(..., "w")`, not the
`regular_file` opener. `plant.py`: a FIFO there blocks init (still blocked at 3 s); a symlink there truncates its target.
The ledger path itself has the same flaw on main 02686548f (`plant_ledger.py`), so `UX-1643` added a second instance.

## Decomposition

surfaces: `PoolController.__init__` in `tools/jobserver/controller.py`
guards: a FIFO, a symlink, a directory at the ledger or `.acquires` path
gap: two opens bypass `regular_file`
track: judgement — fail the init or run without the count

## Required Fix

The ledger and its `.acquires` file open through `regular_file` (no follow, non-blocking, must be a regular file).

## Out of Scope

Other files beside the ledger.

## Acceptance Test

`plant.py` and `plant_ledger.py` with fifo and link: init fails fast or refuses, the symlink target is untouched.
Mutation: revert either opener (red).

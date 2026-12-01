# UX-1485: a token costs a bounded number of operations

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-1456, UX-1484 | **Found by:** the jobserver corner-case scenario doc, 2026-12-01 (Ruslan's thread) | **Serves:** every jobserver capture with token-holding wrappers | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** none — no test file is written yet; the guard is named when the row is taken, and its Acceptance Test is a count.

## Motivation

UX-1484 showed 32 wrapped clients sharing three tokens and finishing.
Nothing counts what a token costs: the pool reads one byte per
operation in `_drain_global` and `note_done`, and each wrapped tool
spawns helper processes whose number nothing bounds. The cost is
invisible to a timing test on a fixture of this size.

## Decomposition

Input classes: a drain of an empty pool; a drain of a pool holding one
token; a drain holding many; a `note_done` with and without a pending
byte; a wrapped tool that runs no helper; one that runs one; one that
runs a helper per input file.

## Required Fix

Replace the per-byte reads in `tools/jobserver/pool.py`'s `_drain_global`
and `note_done` with one bulk read, and bound the helper processes a
wrapped tool starts to a fixed number independent of its input count.
This stacks on round 180's rewrite of `pool.py` and `_common.sh`, so it
starts after round 180 lands and is written against that tree.

## Out of Scope

Timing. A count is the claim; wall time moves with the machine and is
not read. The fifo and pipe auth styles' semantics, unchanged.

## Acceptance Test

Counted, not timed: on a fixed fixture, the number of `read` calls on
the pool descriptor and the number of helper processes started per
wrapped tool are each at most a bound stated in the task file, measured
before and after the change with the command and fixture pasted. The
bound is a measurement taken at landing, not a figure written here.

## Outcome

_Not started._

# UX-2352: a shim row lost to a full filesystem leaves no unrecorded mark

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** merged-head breaker on round 231 (UX-2140, cc0e8297c, 2026-12-19), `scratchpad/q/brk3/t5` | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A shim decision row that does not land touches `decisions.unrecorded`, so `joined_load` reads own unknown. The mark is
a file create and fails the same way the row did when blocks and inodes are both exhausted: on a tmpfs with
`size=16k,nr_inodes=8` the row is lost, no mark lands, and `joined_load` reads `[]` with a live -j8 giant (with inodes
free, the mark lands and own reads unknown, as designed).

## Decomposition

surfaces: `tools/native_trace/bwrap_shim.py` (the mark), `tools/jobserver/lifecycle.py` (who creates it)
guards: a row refused on a full tmpfs leaves own unknown
gap: the mark needs the same resource the lost row needed
track: judgement: the controller pre-creates the mark empty and the shim marks by a write needing no new inode, or the
reader counts rows against a shim-side count

## Required Fix

A lost decision row leaves own unknown on every filesystem state the row itself can fail on.

## Out of Scope

Making the row land.

## Acceptance Test

Blocks and inodes both exhausted: the shim's row is refused and `joined_load` reads None (container).

# UX-2042: the wrapper's value reader, bga_make_mf and bga_keep, is deleted once the gate's readings are in

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-1858 | **Found by:** round 213, lane B close brief | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_wrapper_row_names_the_fifo_it_read.py

## Motivation

`tools/jobserver/client/wrappers/_common.sh` reads a make's value (`bga_make_mf`, `bga_keep`) to name a gateless
capture. UX-1858's readings (4 vCPU CI on push, the 16-core graviton `gate` leg, fdsdk x2) and the fdsdk census are
not taken, so the reader stays until they are.

## Decomposition

surfaces: `tools/jobserver/client/wrappers/_common.sh`
guards: the wrapper row cells; UX-1858's instrument
gap: a value reader kept past the evidence that would retire it
track: mechanical - deletion after the readings are recorded in UX-1858's Outcome

## Required Fix

Delete `bga_make_mf` and `bga_keep` from `tools/jobserver/client/wrappers/_common.sh` once UX-1858's readings and
the fdsdk census are recorded.

Question for the owner, in this row: may a gateless capture go from held to named at element level?

## Out of Scope

Out of scope: the readings themselves (UX-1858); the owner's answer to the question above.

## Acceptance Test

`grep -n 'bga_make_mf\|bga_keep' tools/jobserver/client/wrappers/_common.sh` prints nothing, and
`python3 -m pytest tests/unit/test_a_wrapper_row_names_the_fifo_it_read.py -q` passes. Mutation: restore `bga_keep`
and the grep prints its line (red).

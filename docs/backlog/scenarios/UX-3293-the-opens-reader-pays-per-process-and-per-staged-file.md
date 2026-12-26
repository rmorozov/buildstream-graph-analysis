# UX-3293: the opens reader pays per process and per staged file

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** round 291, the breaker's second pass on UX-1802, and round 274's | **Serves:** R3 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `tracer` · slow

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The opens pass of the Plane 2 report grew twice with nothing to hold it. Round 274: a block of one line costs the reader four times a
line of a long block (1,000,000 paths, 5.56 s against 1.42 s). Round 291 (`UX-1802`): it reads each START and END too, 5.1 s of CPU for
400,000 processes, 3.3 s before, and the aliases of 900,000 staged files hold about 350 MB while an element is judged.

## Joined in round 325

Raised from Low (`UX-3751`): rounds 274, 291 and 310 each found a reader whose cost grows with the build.

## Decomposition

surfaces: `OpensReader._image` and `_tails` in `tools/bst_native_build_tracer.py`
inputs: a log of many short processes; one of long blocks; a dependency of 900,000 files; a consumer with no unknown path
journey: capture, then the Plane 2 report

## Required Fix

Read a START's program and its end without a regular expression per line, and keep an alias set only for the names a consumer opened
under a path nobody staged.

## Out of Scope

The hook's log format.

## Acceptance Test

A synthetic log of 400,000 processes reads in no more CPU than before `UX-1802`, by a count of regular-expression calls rather than a
clock; the alias set of one dependency is bounded by the consumer's unknown paths. A mutation that builds every alias reddens it.

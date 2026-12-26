# UX-2353: joined_load re-reads the whole decisions file every tick

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 231's verifier and merged-head breaker (UX-2140, cc0e8297c, 2026-12-19); UX-2016's pass 2 Low 10 in its design form | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3761; the guard is that row's

## Motivation

`memory.joined_load()` parses the whole decisions file on every 250 ms tick, where `MemoryGate` tails only what is new:
0.07 ms at 25 rows, 5.3 ms at 2,500, 89.6 ms at 25,000 (verifier, `scratchpad/scale.py`); 243 ms at 100,000 rows
(breaker t2). A field build with tens of thousands of sandboxes spends a third of the tick on it.

## Decomposition

surfaces: `tools/jobserver/memory.py` `joined_load`
guards: tick time at 100,000 decision rows
gap: no incremental tail for the liveness read
track: judgement: share MemoryGate's tail (offset, same-file check) and keep a live set pruned by the proc table

## Required Fix

`joined_load` reads each decision row once, with the same replaced/truncated-file handling as MemoryGate's tail.

## Out of Scope

The proc table walk itself.

## Acceptance Test

At 100,000 decision rows, `joined_load` costs under 5 ms a tick after its first read, with the same result as a full read.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3761`](UX-3761-a-token-waits-for-nobody-or-a-tick-grows-with-the-build-and-the-pool-runs-below-its-size.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

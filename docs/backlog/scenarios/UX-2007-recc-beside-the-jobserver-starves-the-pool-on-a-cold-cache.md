# UX-2007: recc beside the jobserver starves the pool on a cold cache, 44% slower than recc alone

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-1812` | **Found by:** CodSpeed x64 run 47901139210, `recc` leg (2026-12-07) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Guard:** none — open, no guard named yet

## Motivation

Priority kept High by the owner, 2026-12-11 (decision D1 of the 2026-12-08 overview).

`tools/recc_arms.py` over the `recc` leg (examples/19, 257 units, x64, 8 usable CPUs, 3 repeats):

```text
arm        giant pk/work  hits miss  idle starved  wall s  cost s
recc-cold      8/785         0  257     -       -      11    10.6
both-cold    7-8/785         0  257  0.23-0.26 0.51-0.59  14-16  10.1-10.3
recc-warm    5-7/271       257    0     -       -       8    10.0-10.2
both-warm    3-6/271       257    0  0.37-0.46 0.31-0.33   9     9.5-9.6
graviton_arms.sh walls: recc-cold 13.3s, both-cold 19.2 [18.4-19.8]s (+44%), recc-warm 10.6s, both-warm 12.6s (+19%)
```

The same work and the same CPU (63 s against 63 s), but more than half the pool's time is starved. A recc miss runs
`-M`, then the compile, then an upload, all under one token, and the giant's peak falls. Which of the three holds the
token while it waits is unread.

Run 47990286182 (2026-12-08, `giant_lines 9800`) took the wall gap away, but not the starvation:

```text
arm        giant pk/work  hits miss  idle       starved    wall s  cost s  avoid s
recc-cold      8/785         0  257     -          -          44-45  14.9     -
both-cold      7/785         0  257  0.09-0.10  0.41-0.42     44     14.1-14.2  -
recc-warm    6-8/271       257    0     -          -           32    12.3    82.3-82.5
both-warm    3-4/271       257    0  0.15-0.69  0.00-0.55     33    11.9-12.3  74.9-75.2
graviton_arms.sh walls: js 44.06s, recc-cold 47.32s, both-cold 48.46s (+2.4%), recc-warm 34.66s (-21.3% vs js), both-warm 37.23s (+7.4%)
```

The +44% at 1800 lines was mostly fixed per-build cost on an 11 s build. The pool still reads starved at 0.41.

## Decomposition

surfaces: `tools/jobserver/` (the token accounting around a recc invocation), the bwrap shim's recc path
guards: the `recc` leg's both-cold arm against recc-cold, and a unit test on which recc child holds the token
gap: a recc miss holds a token across work that is not a compile, or releases none while it waits
track: judgement

## Required Fix

Read which recc phases hold a token on a miss (deps, compile, upload, action-cache write), from the ledger and the
Plane 2 tree. Hold a token only across the compile. If the upload or the casd round-trip is the wait, release before it.

## Out of Scope

- The warm path's +19%. It is read after this fix, because it may be the same cause at 257 hits.
- recc against a remote CAS: CodSpeed has none, see `UX-1812`.

## Acceptance Test

A rerun of the `recc` leg on x64 reads both-cold within 5% of recc-cold, with starved under 0.10.

## Outcome

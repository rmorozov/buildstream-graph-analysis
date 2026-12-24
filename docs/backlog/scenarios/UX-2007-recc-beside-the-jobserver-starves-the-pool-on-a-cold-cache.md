# UX-2007: recc beside the jobserver starves the pool on a cold cache, 44% slower than recc alone

**Priority:** High | **Status:** 🟢 Done | **Depends on:** `UX-1812` | **Found by:** CodSpeed x64 run 47901139210, `recc` leg (2026-12-07) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Guard:** none — a reading; the withdraw rule it rests on is held by `UX-2140`'s guards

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

**Premise:** falsified. No phase of a miss is a wait that a token is held across, and the pool no longer starves.

### The gap, measured

Which phase holds the token: 4 vCPU container, cold, `giant_lines 1800`, `--jobserver auto`, 257 misses, wall seconds from
the raw trace, by [`phases.py`](../../audits/data/round-282-recc/phases.py); [commands](../../audits/data/round-282-recc/commands.txt) 1 and 4:

```text
phase of a miss                 sum s   share   median ms
recc before the -M               2.49     5%            9
-M                               3.69     7%           14
between -M and the compile       3.40     7%           13
compile                         36.80    75%          139
after the compile (upload, AC)   2.97     6%           10
```

recc's own CPU over the same runs is 13.0 s (`recc_cpu_us` 13022638 in the report), more than the 8.9 s of wall outside `-M` and the compile (its loader runs before
the trace's first stamp): that part is work, so a token given back there would add load, not remove a wait.

### The close, measured

bga-bench runs 51428157906 (9800 lines) and 51430104467 (1800), x64, 8 usable CPUs, 3 repeats, main `2595b00fd`, the logs' lines in
[`codspeed.txt`](../../audits/data/round-282-recc/codspeed.txt):

```text
                       both-cold starved     recc-cold s     both-cold s     median
9800, 2026-12-08       0.41-0.42             46.99-47.78     48.42-48.62     +2.4%
9800, this run         0.00                  28.40-28.82     28.50-28.82     +0.4%
1800, 2026-12-07       0.51-0.59             13.3            18.4-19.8       +44%
1800, this run         0.00                   9.73-9.94      10.88-10.96     +11.5%
```

What changed in between is `UX-2140`: a CPU cause withdraws only while the pool's own jobs exceed the cores. 90-92 ticks of
each 9800 both-cold build now hold on `outside_load`, where the old rule withdrew. No arm ran the old rule on this day, and
every arm's wall fell, so the attribution is from the controller's own counts, not from a pair.

Mutation: none - no code changed for this row.

### Deviation from the Required Fix

No release before the upload: the reading above is against it. The Acceptance Test holds at 9800 lines, the size of the
row's last reading; at 1800 the starved half holds and the wall half does not. That gap has no empty pool in it: `UX-3183`.

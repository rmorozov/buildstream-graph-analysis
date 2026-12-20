# UX-2009: on an oversubscribed graph, auto shares the pool fairly and the giant on the critical path runs 36% longer

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2354 | **Found by:** CodSpeed x64 run 47990286182, `mixed` leg (2026-12-08) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Guard:** none — open, no guard named yet

## Motivation

Owner, 2026-12-11 (decision D2): warn now (`UX-2015`), and an architect designs critical-path-first grants (`UX-2016`).
UX-2016 (round 217) measured the cause: the narrows take no token and the pool sat empty; the fix is `UX-2140`.

examples/13 (the giant plus 24 single-core elements, all ready at once), x64, 8 usable CPUs, 3 repeats, median [min-max]:

```text
$ examples/11-serial-giant/graviton_arms.sh mixed
off4    wall 34.22 [33.84-35.51]s  cpu 161s  giant 10.8s span, width 8, eff 7.2
off32   wall 45.72 [45.14-46.34]s  cpu 199s  giant 10.5s, eff 7.2
auto32  wall 50.62 [50.50-51.91]s  cpu 197s  giant 14.3s, eff 5.1   -> +10.7% vs off32
```

With 32 builders on 8 cores, the pool hands its tokens to the 24 narrow jobs as freely as to the giant. The giant is
on the critical path, yet its effective width falls from 7.2 to 5.1. The 2026-09-25 Graviton reading of the same
graph at 8 builders was auto -18% (16 cores).

Lane Q's reading after `UX-2140` (bga-bench run 50519651313, head 3faba4d4f, `graviton_arms.sh mixed`, 3 repeats,
CodSpeed x64 Ryzen 9950X, 8 of 16 vCPUs): the giant's effective width rises from 5.1 to 6.6 and auto32 sits +4.7%
over off32 (median 47.44 s against 45.33 s), down from +10.7%. The remaining gap is the head, which `UX-2354` names.

## Decomposition

surfaces: `tools/jobserver/` (grant order), `bga/correlate.py` (the builders recommendation for an oversubscribed graph)
guards: the `mixed` leg's auto32 against off32, and a unit test on grant order with a critical-path holder waiting
gap: the pool sits empty: it opens at cores - builders, and CPU pressure from pinned elements withdraws its tokens (`UX-2016`'s measurement; not grant order)
track: judgement

## Required Fix

When the pool is short, a token goes to the critical path's holder before a narrow element's. The architect decides
between that and refusing a builders count above cores, so that the recommendation never proposes 32 on 8.

## Out of Scope

- The `off4` arm beating both 32-builder arms: bst's own scheduling with too many builders, not the pool.
- Admission on memory: `UX-1005`'s queue.

## Acceptance Test

A rerun of the `mixed` leg on x64 reads auto32 at or below off32, with the giant's effective width at least 6.5.
The leg also prints a `patched32` arm (auto at 32 builders under `--bst-patch jobserver`): reported, not gating.

## Outcome

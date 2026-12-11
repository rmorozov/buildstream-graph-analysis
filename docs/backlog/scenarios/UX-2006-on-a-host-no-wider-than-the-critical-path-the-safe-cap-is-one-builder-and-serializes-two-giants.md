# UX-2006: on a host no wider than the critical path, the safe cap is one builder and serializes two giants

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** CodSpeed x64 run 47901139210, `twogiants` leg (2026-12-07) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Guard:** `tests/unit/test_two_ready_critical_chains_get_two_builders.py`

## Motivation

`bga/correlate.py:1946` sets `safe_cap = max(1, host_cpu_count - critical_path_max_jobs)`. On 8 usable CPUs with
a critical path of max-jobs 8 it reads 1, so two ready giants run one after the other.

```text
$ examples/11-serial-giant/graviton_arms.sh twogiants   # x64, 8 of 16 vCPUs, 3 repeats, median [min-max]
off      wall 44.9 [44.9-47.5]s  cpu 222s  giant-peak 8   span 42.6-44.5s
autocap  wall 66.3 [65.8-66.6]s  cpu 207s  giant-peak 8   span 62.3-63.1s   (--builders 1)  -> +47.7%
```

On Graviton (16 cores, cap 8) the same leg held. The rule only checks host width against one chain's width. It never
counts how many critical chains are ready at the same moment.

Run 47990286182 (2026-12-08) read the floor before the fix: `SAFE_MIN=2` gives `--builders 2`.

```text
twogiants off 45.18 [45.17-47.40]s, autocap 45.67 [45.15-45.93]s  (+1.1%, giant-peak 7)
widechain off 62.93 [62.88-64.73]s, autocap 64.64 [64.57-65.37]s  (+2.7%)
```

## Decomposition

surfaces: `bga/correlate.py` (the cap), `examples/11-serial-giant/graviton_arms.sh` (`SAFE`, the same rule)
guards: a unit test on the recommendation with two ready critical chains on a host as wide as one
gap: the cap counts cores left beside one chain, not the chains that must run together
track: judgement

## Required Fix

The safe cap is never below the number of critical chains the graph has ready together. The proposed builders for
`twogiants` on 8 cores is then 2, and auto lends each giant the pool. The architect picks between that floor and
"cores minus the narrowest of the concurrent chains". `graviton_arms.sh`'s `SAFE` reads the same function, not a copy.

## Out of Scope

- Admission ranking between the two giants: `UX-1005`'s queue, not the cap.
- Hosts narrower than one chain's max-jobs: the rule already floors to 1 there, and one builder is right for one chain.

## Acceptance Test

The recommendation for two concurrent critical chains of max-jobs 8 on 8 cores proposes 2 builders. A rerun of the
`twogiants` leg on x64 reads autocap within 5% of `off` or better.

## Outcome (round 212, 2026-12-11) — 🟢 Done

**Premise:** held — on 8 CPUs with a max-jobs-8 chain the cap read `max(1, 8 - 8)` = 1 builder.

Restores: the safe builder cap is never under two where two chains are ready together
(`bga.correlate.safe_builder_cap`, `SAFE_BUILDERS_MIN = 2`, never past the ready-set width), and
`graviton_arms.sh`'s `SAFE` calls that function rather than copying it.

```text
$ for n in 4 8 16 40; do python3 -c '...safe_builder_cap(n, min(n, 8))' $n; done
4 2 / 8 2 / 16 8 / 40 32          (before: 1 / 1 / 8 / 32)
```

Run 47990286182 is the reading for this floor: `twogiants` +47.7% -> +1.1%, `widechain` +2.7%.
The fdsdk fixtures in `test_the_builders_line_*` move from 1 to 2 auto builders (4 cores, chain 4, ready set 17);
the builders line names the floor ("at least two ready chains").

| Mutation | Guard |
|---|---|
| `SAFE_BUILDERS_MIN = 1` | red: two chains of 8 on 8 cores read 1; the script's line prints 1 |

### Deviation from the Required Fix

The floor is a constant two, capped by the ready-set width, not a count of concurrent critical chains: the replay
publishes no such count, and two is the reading run 47990286182 validated.

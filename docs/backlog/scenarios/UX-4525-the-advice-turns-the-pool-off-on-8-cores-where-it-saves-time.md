# UX-4525: the advice turns the pool off on 8 cores, where it saves time

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-4524`, round 370 | **Serves:** R4, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_builders_line_sizes_by_host_regime.py`

## Motivation

`bga analyze` on the `4x8` captures of round 370, 8 usable CPUs, `max-jobs` 8:

```text
Builders: 3 with --jobserver off, max-jobs 8 - a small host: 8 cores, no more than the critical path's max-jobs=8,
so the chain alone fills them and --jobserver auto has no idle cores to lend; ...
    auto: --builders 2 --max-jobs 8 --jobserver auto - 10.5 min; a 4-vCPU (2-core SMT) auto pair read 235 s -> 233 s, ...
```

The same change built with the pool took 618 s against 655 s. Of three changes, two were 5% and 6% faster and one 1% slower.
The rule asks only what the pool can lend. On this host it saved by ending the crowd: the same compile took 2% to 12% less CPU.
On 4 cores (`UX-4520`) it saved nothing, so the rule holds there.

## Decomposition

surfaces: the `Builders:` line and its approaches in `bga/cli.py`, `capacity_recommendation` on the page
inputs: 4 cores with a chain at 4; 8 with a chain at 8, crowded and not; a serial chain; a host with more cores than the chain
track: judgement: whether a core count or the run's own wait for a core ends the small host

## Required Fix

- Decide where a small host ends: at a core count, or by the run's own wait for a core.
- Quote the 8-CPU reading, not the 4-vCPU one, where the host is nearer to it.

## Out of Scope

Hosts of 16 cores and more, and the pool's own size.

## Acceptance Test

On the three `4x8` captures of round 370 the proposed approach has `--jobserver auto`, or says that the pool read 6% faster to 1% slower there. On round 364's captures it stays off.

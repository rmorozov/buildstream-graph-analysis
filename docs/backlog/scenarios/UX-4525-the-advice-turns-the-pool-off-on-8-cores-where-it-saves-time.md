# UX-4525: the advice turns the pool off on 8 cores, where it saves time

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-4524`, round 370 | **Serves:** R4, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_builders_line_sizes_by_host_regime.py`
**Raises:** `bga/cli.py` `bga/correlate.py` - a third case of the line, with its reading.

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

## Decision (round 380, 2026-12-31)

The owner chose to fix it before the next release. The small host ends at a core count: from 8 to 15 cores a chain that can fill them is `crowded` where the replay asks for two builders or more, and the pool is proposed at that count. The run's own wait for a core does not tell the two apart: the 4-core captures, where the pool saved nothing, waited as well. Nothing was read at 5 to 7 cores or at 16 and more with so wide a chain, so they keep `off`.

## Outcome (round 380, 2026-12-31) — 🟢 Done

**Premise:** held: three of three `4x8` captures printed `--jobserver off`.

```text
$ bga analyze RUN | grep '^Builders:'       before                         after
255c7c61, 4x8, 8 cores                      4 with --jobserver off         4 with --jobserver auto, max-jobs 8
2a2675bb, 4x8, 8 cores                      3 with --jobserver off         3 with --jobserver auto, max-jobs 8
efeb09ef, 4x8, 8 cores                      3 with --jobserver off         3 with --jobserver auto, max-jobs 8
round 360, the-rest, 4 cores                4 with --jobserver off         4 with --jobserver off, max-jobs 4
```

The auto row quotes the reading of 8 CPUs: "three real changes on 8 usable CPUs, at 4 builders, took 6% and 5% less time with it, and 1% more". Where one builder is proposed there, it quotes one wide element alone: 33.4 s off, 34.7 s auto.

### Mutations verified red and reverted (6)

| # | mutation | reddened |
|---|---|---|
| C1 | no host is crowded | `test_a_pool_is_proposed_where_elements_crowd_eight_to_fifteen_cores` and two others |
| C2 | 4 cores are crowded too | the same, and three of `UX-1368` |
| C3 | 16 cores are crowded too | the same |
| C4 | one builder is a crowd | the same, and `test_one_element_alone_on_eight_cores_quotes_its_own_reading` |
| C5 | the 4-vCPU reading is quoted at 8 | `test_one_element_alone_on_eight_cores_quotes_its_own_reading` |
| C6 | the pool is sized as on a host with idle cores | `test_the_crowded_lines_quote_the_reading_of_eight_cores` |

### Deviation from the Required Fix

None. The readings are at 4 builders and two of the three proposals are 3: at 3 with the pool nothing was built.

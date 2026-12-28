# UX-2664: a shrunk patched pool cannot grow back while any job is unsettled

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-2610 | **Found by:** round 249, reading `MemoryGate.withhold` for a build of many elements | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_the_patched_pool_fits_the_memory.py

## Motivation

`withhold` holds every add while a live process is above its element's finished peak. `UX-2143` asks that for a stock run
of one giant; in a patched build of many elements the state is the normal one. A two-builder patched run of a 300-element
graph (4 CPUs, 15 GB, peak use 1.6 to 2.5 GB): for 163.5 of the 197.7 s with a process live, one of them was to end above
its element's finished peak (820 of 11,543 processes; its `trace.log`), and 32 of 100 samples of the gate file over 25 s
read `red`. So a pool that a pressure spike shrank stays narrow (`repro.py` case E): opened at 31, now 10, 118 GiB free, one job
10 MiB past its element's peak, 1,200 low ticks:

```text
pool 10 -> 10   ('hold', 'rss_unsettled')
```

## Decomposition

surfaces: `tools/jobserver/memory.py` (`withhold`)
guards: a cold gate with demand under the patch; the first cc1 of a giant that grows for minutes
gap: an unsettled peak holds every add, with or without memory to spare
track: one Decision with `UX-2610`, round 249

## Required Fix

Under the patch, a token that was taken comes back, one a minute and no wider than the pool has been, while a small job
grows, when the add's sum fits and since the pool last moved every token was a build's own (`pool + 1` builds live at
once). A large job still growing (512 MiB) holds it, since its end is not known.

## Out of Scope

A stock run (`UX-2143`), whose opening width is bst's `max-jobs` and comes from adds.

## Acceptance Test

Case E grows by one a minute, to the 16 builds that run, and the breaker's growing giants pass the memory nowhere main does
not; mutations: no pace, no width, any growing job holds, a large one does not, whatever the builds, past the sum, the opening width not known (container).

## Outcome (round 249, 2026-12-22) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

```text
main   E opened 31, now 10, 118 GiB free, a job 10 MiB past its peak, 1,200 ticks   pool 10
v11    E                                                                            pool 14
```

One token a minute, to the 16 builds that run. The breaker's 24 slow growers pass the memory in none, its regrowths after pressure in none that main survives.

### Mutations verified red and reverted (11)

| # | mutation | reddened |
|---|---|---|
| E | only settled comes back | `test_a_growing_giants_pool_takes_back_one_token_a_minute` and 2 more |
| E2 | no pace | `test_a_growing_giants_pool_takes_back_one_token_a_minute` and 1 more |
| E3 | the pace does not start again | `test_a_growing_giants_pool_takes_back_one_token_a_minute` and 1 more |
| E4 | wider than it has been | `test_a_growing_giants_pool_takes_back_one_token_a_minute` |
| E5 | large growing one ignored | `test_a_token_taken_comes_back_when_what_runs_fits[a-large-one-grows]` |
| E6 | any growing one holds | `test_a_growing_giants_pool_takes_back_one_token_a_minute` and 2 more |
| P7a | beside a growing job whatever the builds | `test_a_token_taken_comes_back_when_what_runs_fits[a-small-one-grows]` |
| P7b | past the sum when one may return | `test_a_token_taken_comes_back_when_what_runs_fits[it-does-not]` |
| P7c | the builds of this tick alone | `test_a_token_taken_comes_back_when_what_runs_fits[a-small-one-grows]` |
| P7d | the builds of any width | `test_a_token_taken_comes_back_when_what_runs_fits[a-small-one-grows]` |
| P7e | the opening width not known | `test_a_pool_that_shrank_before_the_gate_was_read_knows_its_width` |

### Deviation from the Required Fix

Only within the add's sum: five designs let a token back past it, and each overran where main does not (passes 5 to 8). So
beside a live element's large ended job a shrunk pool stays narrow until that element ends; `UX-2667`.

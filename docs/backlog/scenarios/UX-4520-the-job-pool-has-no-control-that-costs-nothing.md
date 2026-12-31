# UX-4520: what the job pool saves on a small host is not known, and nothing free was built beside it

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the owner's question of 2026-12-30 about the long build with the pool (`UX-4460`) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** none — a reading, not code

## Motivation

Round 360 built 383 elements with the pool in 3.1 h, and was stopped at 4.9 h without it, on another processor. Read again, the pool's capture says it had no slot to lend for 84% of the time: with 4 builders on 4 cores each builder's own job already fills the cores.

```text
time with 0 extra slots                         9,250 of 11,011 s
elements that used the pool and held no slot    208 of 239
```

A pool that lends nothing does what `--max-jobs 1` does for free. A test of "pool on" against "pool off" alone would give the pool credit for that.

## Decomposition

surfaces: `docs/audits/data/round-364/`, `.github/workflows/builders-pair.yml`
inputs: three freedesktop-sdk changes of rounds 344 to 358, each on two free 4-core runners, the second in another order
track: judgement: which setting a small host should use

## Required Fix

Each job builds its change this many ways on its one runner:

| arm | builders | jobs an element | pool | what it is for |
|---|---|---|---|---|
| `4x4` | 4 | 4 | off | today's setting, first and last: the last shows the runner's drift |
| `4x4+pool` | 4 | 4 | on | the setting of the long build |
| `4x1` | 4 | 1 | off | the same limit of 4 jobs, for free |
| `2x4+pool` | 2 | 4 | on | the pool with slots to lend |
| `2x4` | 2 | 4 | off | the same without the pool |
| `2x2` | 2 | 2 | off | its limit of 4 jobs, for free |

Time, the host's CPU and its peak memory are read. The expectation is in `docs/audits/round-364.md`, pushed before the first build.

## Out of Scope

Hosts of 8 cores and more (`UX-1280`), and the patched BuildStream (`--bst-patch`).

## Acceptance Test

`docs/audits/round-364.md` has the table of every arm, each sentence of the expectation answered right or wrong, and the setting that a 4-core host should use.

## Outcome (round 364, 2026-12-31) — 🟢 Done

**Premise:** held that nothing free was built beside the pool; wrong that `--max-jobs 1` could stand in for it.

Six jobs, 37 builds, all with exit 0 (run 52857388475). Ratios to the job's own `4x4`:

```text
           time   host CPU   peak memory
4x4+pool   1.02   1.00       0.95
4x1        1.50   0.79       0.93
2x4+pool   1.00   0.98       0.96
2x4        1.00   1.00       0.95
2x2        1.04   0.90       0.90
```

A 4-core host should leave the pool off and use 2 or 4 builders with 4 jobs each. The table of every arm and the six sentences, three right and three wrong, are in [round 364](../../audits/round-364.md).

No mutation: a reading, no guard. Each arm also kept every compile's CPU and wait, which `UX-2284` can fit its curve from.

**Deviation:** `2x4` and `2x2` were added to the plan, so that `2x4+pool` is not credited for its two builders. Five builds of 42 were left out for time.

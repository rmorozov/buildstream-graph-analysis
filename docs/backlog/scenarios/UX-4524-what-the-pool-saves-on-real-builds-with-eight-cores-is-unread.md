# UX-4524: what the job pool saves on real builds with eight cores is unread

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the owner's question of 2026-12-31, after `UX-4520` | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Guard:** none — a reading, not code

## Motivation

`UX-4520` found that the pool saves nothing on 4 cores, on three real changes. On 8 cores only made-up projects were read (bga-bench run 47901139210):

```text
the giant held to 3 jobs     45.1 -> 35.3 s   -21.7%
8 jobs on 8 cores            33.4 -> 34.7 s    +3.9%
```

So the pool should pay where `max-jobs` is below the cores, and nowhere else. No real build has said so.

## Decomposition

surfaces: `docs/audits/data/round-364/`, `.github/workflows/builders-pair.yml`
inputs: the three changes of `UX-4520`, each on one Ryzen 9950X job of 8 usable CPUs
track: bounded: the harness exists, the arms are new

## Required Fix

Each change is built these ways, one after another on one machine:

| arm | what it is for |
|---|---|
| `4x8` | what bst does by itself on 8 cores; first and last |
| `4x8+pool` | the pool where each element may already fill the host |
| `4x4` | a project that holds `max-jobs` under the cores |
| `4x4+pool` | the same with the pool, which may lend past 4 |
| `2x8+pool`, `2x8` | fewer builders, as `bga` advises beside the pool |

At most 100 paid minutes a change, 300 in all. The expectation is pushed before the first build.

## Out of Scope

16 cores (`UX-1280`), a full LLVM (`UX-3745`), and recc.

## Acceptance Test

`docs/audits/round-370.md` has the table of every arm, each sentence of the expectation answered, and the advice for 8 cores in `docs/guides/jobserver.md`.

## Outcome (round 370, 2026-12-31) — 🟢 Done

**Premise:** held that no real build had been read; wrong that the pool pays only where `max-jobs` is below the cores.

Three jobs, 15 builds, all with exit 0 (runs 52927288822 and 52940943400). Time against the job's own `4x8`:

```text
           255c7c61  2a2675bb  efeb09ef
4x8+pool       0.95      1.01      0.94
4x4            0.98      1.17      0.99
4x4+pool          -      1.00      0.94
2x8+pool          -         -      0.95
```

An 8-core host should turn the pool on; `max-jobs` then no longer matters. Every arm and the six sentences are in [round 370](../../audits/round-370.md).

No mutation: a reading, no guard. `UX-4525` is filed: `bga analyze` proposes the pool off on these three.

**Deviation:** six arms of 21 were left out for time, `2x8` in every job. 234 of the 300 minutes were paid, 33 of them for three starts that built nothing.

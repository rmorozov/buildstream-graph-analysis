# UX-4008: no command compares two releases

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4000, UX-4007 | **Found by:** round 337, the second slice of [`UX-3746`](UX-3746-no-answer-says-how-build-cost-moved-across-releases.md) | **Serves:** R7, R8 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_two_releases_are_compared_by_what_they_cost.py`

**Raises:** `bga/needs.py`, `bga/schemas.py`

## Motivation

A capture can name its release (`UX-4007`), and nothing reads the name. [`release-cost.md`](../../design/release-cost.md) holds the answer wanted, with a sample and a script that draws it from a synthetic store.

## Decomposition

surfaces: a `bga` command and its contract, `bga/run_store.py`, `bga/store_aggregate.py`, `docs/guides/cli.md`
inputs: a fix release built after the next major has begun; a release under three nights; marks that are no version; two hosts and classes; failed and undeclared builds; a store and a tree of bundles
track: judgement: a new command and a new contract

## Required Fix

`bga release-trend [--type T] [--bundles DIR] [--format json]`, as the design page's sections 3 to 5 have it.

## Out of Scope

Dates for captures without a mark; the page's drawing; a gate.

## Acceptance Test

The design's synthetic store gives its sample: the planted changes named and nothing else, the rows and the rest adding up to the difference. Mutations: order by first capture; take a release of two nights as a base.

## Decision

`bga/release_trend.py` reads the store or the bundles, and the noise is `bga compare`'s own. What counts as a build is `UX-4000`'s rule, `bga/counted.py`, and is not written a second time here.
Section 8 of the design page has what building it settled: noise from both sides, the graph asked before `new` and `gone`, a cold build and a cached one apart.

## Outcome (round 339, 2026-12-27)

**Premise:** held: `main` at `0d14e8ad7` records `release`, and no command reads it.

**The design's store, by the command** (132 captures of a real cmake build's elements, releases planted by round 337's script, 0.32 s):

```text
$ python docs/audits/data/round-339/design_store.py <a capture's run> /tmp/design
  release  builds      time   longest  elements' time  core-hours  change in time
  27.0.0       10  62.6 min  63.0 min      1 h 36 min        4.17
  27.1.0       10  65.4 min  65.6 min      1 h 41 min        4.36  +2.8 min (+5%), against 27.0.0
  27.1.1        2         -         -               -           -  too few: 3 finished builds are needed
  28.0.0       10  71.2 min  71.6 min      1 h 50 min        4.75  +5.8 min (+9%), against 27.1.0

  27.0.0 -> 27.1.0: elements' time +4.2 min
    +4.2 min  components/doxygen.bst  10.3 min -> 14.5 min
      +2.3 s  every other element, inside its noise

  27.1.0 -> 28.0.0: elements' time +9.1 min
    +11.6 min  components/rust-stage1.bst  new
     -2.0 min  components/icu.bst  6.7 min -> 4.7 min
      -22.3 s  components/which.bst  gone
      -10.9 s  every other element, inside its noise

Left out: 88 of another build type, 2 failed.
```

The four planted changes and nothing else. No store holds real nights of two releases yet, so the elements are real and the releases are planted.

**Scale:** a store of 3,012 captures of 700 elements answers in 1.6 s and 61 MB.

**Noise of one side is not enough** (`python docs/audits/data/round-339/noise_sides.py`, a simulation at 3% spread):

```text
nights | of 500 unchanged, called moved: earlier alone, both | +10% found: earlier alone, both
     3 |  81.2   22.0                                        |  77%   59%
     5 |  18.2    2.8                                        |  71%   50%
    10 |   0.8    0.0                                        |  70%   46%
```

**Mutations:** 30, each red on the guard's 39 tests:

```text
order by first capture          a release of two as a base      noise of the earlier alone
versions as text                no window of ten                the oldest builds, not the newest
unfinished builds counted       another type read               no recorded time let in
the rest left out               the noise mark off              too few samples called a move
a seldom-built element judged   the graph not asked             one stray build called new
hosts pooled                    variants pooled                 cold and cached pooled
fetching counted as building    only the last try               the newest build's CPUs for all
a damaged build class, its type, its variant, a damaged trace: one night takes the whole answer (4)
an unread trace read as nothing built, or in part, or its build called finished (3)    a lost element not seen    the context's old name not read
```

**Codex** on PR 578, three P2, all real and repaired: a build whose trace could not be read counted as one that built nothing, so a release looked cheaper (it is left out and
counted now), and one that lost an element did too (BuildStream's own count of what it built is asked; it equals the trace in all 29 real captures of `cutoff-pair-round-303` that have one); a capture with the old `run_context.json` name stopped the command.

**Deviation:** the design judged by the earlier release's noise alone; both sides are asked, at the price of fewer true finds in noisy elements. Under 5 builds a side the answer says that a small move may be chance.

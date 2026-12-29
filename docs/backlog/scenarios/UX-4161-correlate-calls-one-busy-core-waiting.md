# UX-4161: `bga correlate` says "waiting, not computing" of an element that keeps one core busy

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** walk seed 13, finding 3 (2026-12-28) | **Serves:** R2 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_an_element_that_holds_one_core_is_not_called_waiting.py`, `tests/unit/test_correlate.py`, `tests/unit/test_plane_two_reaches_the_findings.py`

**Raises:** `bga/correlate.py`, `bga/findings.py`, `bga/provenance.py`, `tools/dev_finding_coverage.py`

## Motivation

`bga correlate` on a real capture: "lib-c.bst ... runs at only 1.13 cores busy - it is waiting, not computing, despite asking for -j4". The element runs one shell loop, and the
next line of the same report gives it 12.2 CPU seconds in `sh`. It computes on one core and nothing in it is parallel, so a reader looks for a wait that is not there.

## Decomposition

surfaces: `bga/correlate.py` (`_low_cores_step`, the step of 1398), `bga/findings.py`, `bga/provenance.py`
inputs: well under one core busy; about one core, one process; about one core, a wide make behind a serial step

## Required Fix

An element at about one busy core is called serial, with the process that holds the core; "waiting" is kept for one that uses less than a core.

## Out of Scope

The pinned and the starved step, which have their own words.

## Acceptance Test

A capture whose element burns one core in one process does not read "waiting"; one that sleeps does (container).

## Outcome

```text
$ python3 -m pytest -q tests/unit/test_an_element_that_holds_one_core_is_not_called_waiting.py
46 passed in 0.91s
$ bga correlate tests/fixtures/macro_micro/run tests/fixtures/macro_micro/plane2.json | grep -o 'runs at only 0.90.*cc1plus`'
runs at only 0.90 cores busy — it computes serially, about one core on average, 84.5% of its CPU in `cc1plus`
```

"About one core" is 0.8 to 1.25 cores busy: 1.25 is the line that was there, and 0.8 is as far under one core. Real builds, BuildStream 2.8.2 under bwrap, 4 cores: `loop.bst` runs one shell loop under `make -j4`, `nap.bst` a `sleep 9` under it.

```text
loop.bst   printf "a:\n\t@i=0; while [ \$\$i -lt 9000000 ]; do i=\$\$((i+1)); done\n" > m.mk; make -j4 -f m.mk a
nap.bst    printf "a:\n\t@sleep 9\n" > m.mk; make -j4 -f m.mk a
$ bga snapshot --fresh-cache -- bst --builders 1 build all.bst; bga correlate @last; bga analyze @last
```

```text
main     correlate   running at only 0.00-1.00 cores busy — waiting, not computing; look at how they are built before what they build
         analyze     2 elements asked for 4 jobs and ran at a median 0.50 cores busy: waiting, not computing
branch   correlate   running at only 0.00-1.00 cores busy — waiting, not computing: nap.bst; the others compute serially, about one core on average; look at how they are built before what they build
         analyze     1 element asked for 4 jobs and ran at a median 1.00 cores busy: computing serially, not waiting
                     1 element asked for 4 jobs and ran at a median 0.00 cores busy: waiting, not computing
```

By itself an element names who held the core: `core.bst` of `tests/fixtures/macro_micro` reads "0.90 cores busy — it computes serially, about one core on average, 84.5% of its CPU in `cc1plus`", where it read "waiting".

New ids, both added and none renamed: `jobs-serial` in `analyze`, `computing-serially` in `correlate` where no `-jN` was asked for.

| mutation | reddened |
|---|---|
| the line at 1.25 (all wait), at 0 (none does) | 40 cells, 6 cells |
| a binary under half of the CPU is named | 12 cells |
| the old id for a serial element | 12 cells |
| a mixed group called one thing | 2 cells |
| an element that lacked cores by the samples is called serial | its test |
| a serial element counted as waiting too | the count |
| the least CPU named, the unmeasured wait not said | one cell each |

**Not covered:** the reading is a mean. An element that waits half the time and keeps two cores busy the other half reads as one core too; the words say "on average", and the sampled serial stretch, where there is one, tells them apart.
**Deviation:** five cells that said "waiting" of 0.85 to 0.91 cores busy moved: they were this defect, or now use an element that really waits.

# UX-4468: the critical path runs through cached elements and is longer than the build

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-4460`'s build of six large elements, 2026-12-30 | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_critical_path_waits_for_what_the_build_waited_for.py`

**Raises:** `bga/edge_whatif.py`, `bga/graph/edg.py`, `bga/analyzer.py`, `bga/ingest/models.py`, `bga/floors/cold.py`, `bga/structural/analyzer.py` - each asks for the edges that gate

## Motivation

```text
$ bga analyze, giants-mixed of round 360: 6 elements asked for, their dependencies in the cache
WARNING bga.validation.invariants: Model score reduced: T_C (5982650000) < LB (7348600000)
the critical path is 121.6% of the time tasks were running
components/_private/gcc-base.bst  50.6 min (41.3% of path) -> fixing it saves 50.6 min (50.2% of the build)
components/grpc.bst               71.8 min (58.6% of path) -> fixing it saves 38.6 min
1 h 44 min (103.6% of the build) is what these 3 are worth together
```

`grpc` began 1,085 s into the build and `gcc-base` ended at 3,036 s, so neither waited for the other. The chain joins them through `gcc-libs`, `cmake` and 10 more elements that were in the cache: 0 s each, and as good as built.

It needs an element that is rebuilt while what was made from it is still cached. Here the harness removed the artifacts; a cache that lost one, or got only some, does the same.

## Decomposition

surfaces: the critical path and its floor in `bga/`, over `run/trace.json`'s spans
inputs: a cached element between two that built; a runtime dependency that a sandbox still has to wait for; a build with nothing cached
track: judgement: which edges of a cached element a build waits for

## Decision

```text
Route:     an element is buildable when each build dependency is cached and each of their runtime dependencies is, all the way down
           (`_buildable`, `_update_ready_for_runtime_and_cached` in BuildStream 2.8.2's `element.py`). So a build waits for nothing that a cached
           element was made from. An edge from an element that ran into one that did not build is taken out, and one is put in from each
           element that ran and that a built one needs at run time through cached ones. One function says it, for the path, the floors, the slack, the
           replay, the wait attribution and the Monte-Carlo runs
           a graph that does not say whether an edge is a runtime one too: the clock says whether the build waited
           a pull waits for no element, so its edge goes; pulls that ran one after another stay a chain, for the fetchers' queue made them one
Rejected:  every cached element dropped with its edges: what a build needs at run time through it would be lost, and with it a real wait
           the path cut where two overlap: the clock hides a wait that did not bind, and the path would change with noise
Files:     bga/graph/waits.py (new) bga/graph/edg.py bga/analyzer.py bga/normalize/timestamps.py bga/diagnostics/analyzer.py bga/floors/cold.py
           bga/structural/analyzer.py bga/ingest/models.py
Size:      about 110 lines, 90 of tests
Guard:     the new file, over each input
Mutation:  the edges put back; the runtime needs left out, or one level of them; an unrecorded half taken as waited, and as not; a chain of pulls cut
Class:     product
Invariant: no two neighbours on the path that ran at the same time; the path is never longer than the time tasks ran; with nothing cached no edge moves
```

## Required Fix

The chain has no pair of elements that ran at the same time, and is never longer than the time tasks ran.

## Out of Scope

A build where every cached element has only cached dependencies. Declined: its chain is right today, because no edge crosses.

## Acceptance Test

A cached element between two that overlapped: the path holds one of them. Mutation: the edges of a cached element put back.

## Outcome (round 366, 2026-12-30) — 🟢 Done

**Premise:** held. On round 360's six captures, by `docs/audits/data/round-366/path_against_clock.py RUN...`; the first figure is the critical path over the time tasks ran, the second the replay over the lower bound, which can never be under 1:

```text
                     path / time      T_C / LB       elements   neighbours that ran together
                   before   after  before  after  before after  before
giants-mixed        1.216   0.713   0.814  1.032      18     3  gcc-base, python3-installer-bootstrap
the-rest            0.968   0.847   1.110  1.110      19    16  gettext, gcc
giants-llvm         1.000   1.000   0.874  1.000       7     6  -
above-libxml2       0.596   0.596   1.164  1.153      40    39  -
above-libxml2-pool  0.617   0.617   1.157  1.161      29    29  -
giants-rust         1.000   1.000   1.000  1.000       6     6  -
```

After, no two neighbours ran together in any. A simulation of BuildStream's own rule over 294,997 random graphs, 4,752 with nothing cached, found no wait that is not one. Edges do not grow on real graphs (4,666 to 4,320; 1,676 to 1,662; 2,152 to 2,124). The worst made-up one, a cached stack over 1,000 libraries with 1,000 elements on it, gives 1,001,000 edges in 0.9 s.

An independent check of the first version found three more places. What a compiler service would save was summed over the old path, and said "71.8 min -> 0 ms" of `giants-mixed`; the longest path is found again now, 13.9 min, and an element's fetch stays in it. `bga whatif --drop-edge` kept the waits that went through the dropped edge, and lost one that the dropped edge had covered. The heaviest unbranched chain could be longer than the longest path.

### Mutations verified red and reverted (22)

| # | mutation | reddened |
|---|---|---|
| A1 | the edges put back | 14 |
| A2 | runtime needs left out; one level of them; those of a built element behind a cached one | 12, 3, 1 |
| A3 | an unrecorded half taken as waited; as not | 1, 2 |
| A4 | a chain of pulls cut; a runtime need behind one lost | 1, 1 |
| A5 | every edge again in the path, the ready times, the clamp, the wait attribution, the Monte-Carlo runs, the structural figures, the serial chains | 1 to 3 each |
| A6 | the answer of an earlier trace kept | 1 |
| A7 | `--drop-edge` keeps the derived waits; forgets those that stay; loses a covered one, in each of two places | 2, 1, 1, 1 |
| A8 | the compiler's saving summed over the old path; a fetch taken for the compiler | 1, 1 |

### Deviation from the Required Fix

"Never longer than the time tasks ran" has one exception, older than this row: a pull that found nothing and took longer than the build (`UX-4560`, 97 of 8,994 random captures; 822 of 9,228 before). A wait for what a *built* dependency needs at run time is still not in the graph (`UX-4561`).

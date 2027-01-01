# UX-4561: an element also waits for what its dependency needs to run, and no figure says so

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4468 | **Found by:** round 366, reading `_buildable` for `UX-4468`, 2026-12-30 | **Serves:** R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_critical_path_waits_for_what_the_build_waited_for.py`
**Raises:** `bga/correlate.py` `bga/graph/waits.py` - an unread edge that holds the path back through a runtime need; a graph with no trace reads as all built.

## Motivation

BuildStream starts an element when each build dependency is cached and each of *their* runtime dependencies is too, all the way down. bga leaves runtime edges out of what a build waits on. `UX-4468` puts the wait in where the dependency was in the cache. Where it was built, the wait is still missing, so the path can be too short and the wait gets another name. In round 360's captures, elements built that waited for a runtime need that no chain of the graph has:

```text
build            such waits   of them, ended after every other dependency   started before it ended
above-libxml2           814                                            46                         0
above-libxml2-pool      837                                            30                         0
the-rest                922                                             9                         0
giants-*, three           0                                             0                         0
```

Of 2,573 waits none was broken, so the rule holds. 85 held their element last.

## Decomposition

surfaces: `gating_dependencies` in `bga/graph/waits.py`, and the documents that say that a runtime edge does not gate
inputs: a build with nothing cached, a dependency built, one cached, a chain of runtime needs, a graph with `also_runtime` unrecorded
track: judgement

## Required Fix

A built element waits for its build dependencies and for what each needs at run time, all the way down, whichever of them were built.

## Out of Scope

A cached dependency's own needs: `UX-4468`.

## Acceptance Test

`app` builds on `lib`, `lib` runs with `rt`, all three built, `rt` last: the path holds `rt` and `app`. Mutation: the runtime need of a built dependency left out.

## Decision (round 380, 2026-12-31)

One rule, in `gating_dependencies`: a built element waits for its build dependencies and for what each needs at run time, all the way down, whether they were built or cached. An element's own runtime dependency still holds nothing back. A graph with no trace reads as one where everything was built. Where a capture did not record whether a build edge is a runtime one too, the clock says whether it was waited for.

## Outcome (round 380, 2026-12-31) — 🟢 Done

**Premise:** held. `_buildable` asks it, and no edge that the change adds was broken in ten real captures.

```text
$ python3 edges.py RUN      # gating_dependencies, and the edges whose two ends overlap in the trace
                  build edges   waits   ends that overlap        critical path, minutes, before and after
above-libxml2-pool       4666    4913                   0        113.2    115.0
above-libxml2            4666    4560                   0        176.0    176.0
giants-llvm               789     790                   0        169.9    169.9
giants-mixed             2152    2124                   0         71.8     71.8
giants-rust               927     926                   0         90.5     90.5
the-rest                 1676    1710                   0        102.9    106.1
round 370, 255c7c61      2292    2310                   0         15.4     15.4
round 370, 2a2675bb      2292    2332                   0         10.4     11.0
round 370, efeb09ef      2292    2299                   0         10.8     10.8
798668ba                 2292    2357                   0        101.7    101.7
```

Fewer waits than build edges is `UX-4468`: an edge into a cached element is none. Three paths are 2%, 3% and 5% longer. `path_against_clock.py` of round 366 finds no two neighbours of a path that ran together, and the path of `2a2675bb` is 98.8% of the time its tasks ran, from 95.0%. The step takes 6 ms at most.

An unread build edge was looked at only with both its ends on the path. Now an edge can hold the path back while its start is off it: what the start needs at run time is on it. Such an edge is a candidate too, and is named only where the replay without it is shorter. In the ten captures none is.

### Mutations verified red and reverted (5)

| # | mutation | reddened |
|---|---|---|
| A1 | the runtime need of a built dependency left out | `test_what_a_built_dependency_runs_with_is_waited_for`, `test_a_chain_of_runtime_needs_is_waited_for_to_its_end` |
| A2 | a graph with no trace keeps its build edges | `test_what_a_built_dependency_runs_with_is_waited_for` |
| A3 | the needs are followed one step | `test_a_chain_of_runtime_needs_is_waited_for_to_its_end` and two of `UX-4468` |
| A4 | only an edge with both ends on the path is looked at | `test_an_unread_edge_that_holds_the_path_back_through_a_runtime_need_is_named` |
| A5 | one that saves nothing is named too | `test_an_edge_off_the_path_that_saves_nothing_is_not_named` |

### Deviation from the Required Fix

The shape of the graph, its depth and levels, still reads build edges alone. One older fixture put a 25 s runtime need beside a consumer that started at 19 s, which BuildStream cannot do; its later tasks now start when that need ends, with the same figures asserted. A serial chain can now run through a runtime need; the guard of `UX-830` reads the graph of waits, as the chains do.

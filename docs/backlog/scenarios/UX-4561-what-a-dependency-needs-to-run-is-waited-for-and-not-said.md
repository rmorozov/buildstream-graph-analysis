# UX-4561: an element also waits for what its dependency needs to run, and no figure says so

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-4468 | **Found by:** round 366, reading `_buildable` for `UX-4468`, 2026-12-30 | **Serves:** R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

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

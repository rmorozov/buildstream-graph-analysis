# UX-4671: a wait is counted once for each way to it

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-4561 | **Found by:** the daily timing run 53142046948 at `fbcb7fc47`, 2027-01-01, read by the merge steward | **Serves:** R1, R4 | **Topic:** analysis | **Area:** bga | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_the_critical_path_waits_for_what_the_build_waited_for.py`
**Raises:** `bga/graph/waits.py` - the waits that one of the added ones implies.

## Motivation

`UX-4561` gave a built element an edge from everything that its dependencies need to run. Most of these repeat a wait that another edge already implies, and every path walks them all.

```text
$ python3 -m bga.cli gen-synthetic RUN --seed 1 --layers 20 --width 200     # 4,000 elements, 404 runtime edges
waits: 46,628, of 11,396 build edges
$ bga analyze RUN --format json       8.8 s before UX-4561, 13.6 and 14.1 s after
```

## Decomposition

surfaces: `_through_the_cached` in `bga/graph/waits.py`
inputs: a chain of runtime needs, a graph at random, an edge dropped, a capture with cached elements
track: bounded

## Required Fix

An added edge from `a` to `c` goes where another added one comes from an element that waited for `a` itself. What a build waits for stays the same, with an edge dropped too.

## Out of Scope

A project's own build edges that another one implies: they are what it declares.

## Acceptance Test

On graphs at random the closure of the edges is that of the rule followed by hand, and no added edge is implied by others. `bga analyze` of the synthetic run takes what it took before `UX-4561`. Mutation: every added edge kept.

## Outcome (round 381, 2027-01-01) — 🟢 Done

**Premise:** held. One machine, one run a cell but for the first line:

```text
                                         before UX-4561   with it           now
analyze, 4,000 elements                  8.8, 8.9 s       13.6, 14.1 s      8.8, 9.0 s
analyze, 8,000 elements                  25.6 s           47.1 s            27.1 s
view --export, 4,000 elements            17.8 s           26.8 s            17.1 s
analyze, the-rest (389 elements)         3.6 s            3.6 s             3.6 s
waits, 4,000 elements                    11,396           46,628            12,190
```

Nothing else moves: `bga analyze --diagnostics --format json` is the same to the byte on 16 real captures, and 75 sets of dropped edges, 25 on each of three runs, are priced the same by `bga whatif` and by `bga correlate`. On the synthetic run of 1,202 elements only the serial chains differ: an implied edge ended a chain where nothing else joined it.

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| M1 | every added edge is kept | `test_a_wait_that_another_one_implies_has_no_edge_of_its_own`, and 10 of 40 graphs of `test_what_is_waited_for_is_the_rule_followed_by_hand` |
| M2 | an element implies its own wait | 38 of those 40 graphs, and 12 other tests of the file |

### Deviation from the Required Fix

None. The guard counts edges, not seconds: a time compared across machines is no guard (`UX-418`). `make push-check` timed nothing of 4,000 elements, so `UX-4561` passed it; the daily timing run is what reads that.

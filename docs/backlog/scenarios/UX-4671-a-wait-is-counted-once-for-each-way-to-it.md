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

**Premise:** held. One machine, one run a cell but for the first line; before is `2597e6e99`, with it `fbcb7fc47`, each run with `PYTHONPATH` at its tree:

```text
$ python3 -m bga.cli gen-synthetic RUN --seed 1 --layers 20 --width 200     # 400 for 8,000
$ /usr/bin/time -f %e python3 -m bga.cli analyze RUN --format json
$ /usr/bin/time -f %e python3 -m bga.cli view --export page.html RUN
                                         before UX-4561   with it           now
analyze, 4,000 elements                  8.8, 8.9 s       13.6, 14.1 s      8.8, 9.0 s
analyze, 8,000 elements                  25.6 s           47.1 s            27.1 s
view --export, 4,000 elements            17.8 s           26.8 s            17.1 s
analyze, the-rest (389 elements)         3.6 s            3.6 s             3.6 s
waits, 4,000 elements                    11,396           46,628            12,190
```

Nothing else moves: `bga analyze --diagnostics --format json` is the same to the byte on 16 real captures, and 75 sets of dropped edges, 25 on each of three runs, are priced the same by `bga whatif` and by `bga correlate`. On the synthetic run of 1,202 elements only the serial chains differ: an implied edge ended a chain where nothing else joined it.

`before` is `fbcb7fc47`, `now` this change; `2a2675bb`, `255c7c61`, `efeb09ef` are the arms of round 358, `798668ba` the build of round 352, the named ones round 360's.

```text
$ PYTHONPATH=<tree> python3 -m bga.cli analyze <capture> --format json --diagnostics | md5sum
capture                     before        now
798668ba                    2aaa66cdf400  2aaa66cdf400
255c7c61_arms_1-4x8         ed0ebdb37ee8  ed0ebdb37ee8
255c7c61_arms_2-4x8+pool    06db05852e59  06db05852e59
255c7c61_arms_3-4x4         f65a67f0b37a  f65a67f0b37a
2a2675bb_arms_1-4x8         68964b253d2f  68964b253d2f
2a2675bb_arms_2-4x8+pool    7ac906ed88a7  7ac906ed88a7
2a2675bb_arms_3-4x4         d734fc23297a  d734fc23297a
efeb09ef_arms_1-4x8         a28fe5209d27  a28fe5209d27
efeb09ef_arms_2-4x8+pool    c6bf47a28010  c6bf47a28010
efeb09ef_arms_3-4x4         eaf8883f9d7c  eaf8883f9d7c
above-libxml2-pool          39d86b89fbe1  39d86b89fbe1
above-libxml2               8a65483b7109  8a65483b7109
giants-llvm                 96537bba34d3  96537bba34d3
giants-mixed                5a04c5dcf55a  5a04c5dcf55a
giants-rust                 7d24ffc10b5a  7d24ffc10b5a
the-rest                    54148683d271  54148683d271

$ PYTHONPATH=<tree> python3 drops.py <scale> <the-rest> <2a2675bb arm 1> | md5sum      # 75 lines each
before eff039d3f1f091d902332d5b90fffb7f     now eff039d3f1f091d902332d5b90fffb7f
```

`<scale>` is the 1,202-element synthetic run. `drops.py` takes the sorted edges that are not `runtime` and, with `random.Random(1)`, 25 times `r.sample(edges, r.choice((1, 1, 3)))`; it prints `edge_whatif.project(graph, replay_scheduler, sample)` and `correlate.project_without_edges(tasks, run_context, sample, graph.dependencies)` as JSON.

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| M1 | every added edge is kept | `test_a_wait_that_another_one_implies_has_no_edge_of_its_own`, and 10 of 40 graphs of `test_what_is_waited_for_is_the_rule_followed_by_hand` |
| M2 | an element implies its own wait | 38 of those 40 graphs, and 12 other tests of the file |

### Deviation from the Required Fix

None. The guard counts edges, not seconds: a time compared across machines is no guard (`UX-418`). `make push-check` timed nothing of 4,000 elements, so `UX-4561` passed it; the daily timing run is what reads that.

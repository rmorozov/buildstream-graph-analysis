# UX-4380: the comment says that the change moved elements the baseline had only not built, and that a captured build has no capture

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-4221 | **Found by:** the plan of the batch after 0.11.0, 2026-12-30 | **Serves:** R4, R6 | **Topic:** guards | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_comment_lists_only_what_changed.py`

**Raises:** `bga/by_element.py`, `bga/compare.py`, `bga/report/ci_comment.py`, `bga/schemas.py`: this round's four tasks together; the queue, the program of each element and their sentences.

## Motivation

`@class` takes the newest finished build of the class as the baseline. Of reviews, that one built what another change re-keyed. The comment then compares two critical paths over different elements, and lists what is on the second alone under "Elements this change added or moved".
It also says "No Plane 2 capture for the candidate run" wherever `--native-report` was not passed. The kit passes it only with opens traced, so the sentence stands in comments whose verdict was read from that capture.

Over the stored builds of rounds 344, 348 and 352, by the kit's own command, main `9f097c90c`:

```text
47 normal reviews: 44 list elements that the baseline had only not built, 8 in the median and up to 28
                   42 of the 44 judged by CPU time say that there is no Plane 2 capture
```

## Decomposition

surfaces: `bga/report/ci_comment.py`, `bga/compare.py`, `docs/guides/ci-comment.md`
inputs: a baseline that built more, less or the same; an element new in the project; one that came from an action cache; no report, a report without opens, one with them
track: judgement: what the comment may say of a pair that did different work

## Decision

```text
Route:     where one run built what the other did not (the rule of the efficiency gate, `UX-4142`), or took stored output that the other built, the
           paths are not compared and one sentence says so. An element that only the candidate's project has is listed either way
           the heading says "since the baseline", for an earlier build of the class is not the change's parent
           the missing column is explained by what is missing, a record of opened files
Rejected:  list the path's elements that the baseline did build: they are on the path because of what was built beside them
           take the change's parent as the baseline: CI keeps no build of it
```

## Required Fix

The comment names as added or moved only what the two runs show, and says of the capture only what is so.

## Out of Scope

`element_diff` in `--format json`, which states the two paths and not a cause.

## Acceptance Test

On the bundles of the three rounds no comment lists as moved what the baseline did not build, and none that was judged by CPU time says that there is no capture. Mutation: the paths of other work compared again (red).

## Outcome (round 356, 2026-12-30)

**The gap and the close**, each judged build of the three rounds by the kit's own command, 59 s a side:

```text
$ python3 docs/audits/data/round-356/comments.py BUNDLES
                                                              9f097c90c   now
normal reviews (47): list as moved what was only not built           44     0
                     judged by CPU time, say there is no capture     42     0
slowed reviews (23): the same two                                21, 23  0, 0
nights (15):         the same two                                  0, 2  0, 0
```

Such a comment now says: "**Elements** — none was added to the project since the baseline. The two runs did not build the same elements, so the critical paths are not compared."

**Mutations**, each alone, over the round's four guards and four older ones:

```text
the path of other work is compared         2 failed   no pair is of other work                   4 failed
every pair is of other work                4 failed   taken from the store counts as built       1 failed
the added ones are dropped too             7 failed
```

**Deviation:** none.

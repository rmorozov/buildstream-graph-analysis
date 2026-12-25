# UX-3601: a change beside the critical path settles a total that it did not lengthen

**Priority:** Low | **Status:** 🟢 Done | **Found by:** round 309's verifier, 2026-12-25 | **Serves:** R1, R3 | **Topic:** cli | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_changed_elements_are_judged_by_themselves.py`

## Motivation

`UX-3425` lets the re-keyed elements settle a total whose direction the unchanged ones leave open, by their summed time. Seventeen elements on four
builders: the unchanged ones on the critical path ran 8% slower by noise, and the one re-keyed element, on an idle builder, went from 10.5 s to 21 s
under a wall of 46 s:

```text
Verdict: REGRESSED
  the one timed element with a new cache key took 98% longer than the unchanged ones predict (63% to 132% longer with noise), 10.4s in all
exit 4
```

The element did get slower and the build did take longer; the first did not cause the second. With the element unchanged the verdict is `no change beyond
host speed`, exit 0.

## Decomposition

surfaces: `_rekeyed_settle` in `bga/compare.py`, the critical path of each run
inputs: a changed element on the path, beside it, and beside it while it holds a builder that the path waits for
journey: R1 reads a red gate and looks for the seconds in their element
gap: summed element time stands in for wall time

## Required Fix

The re-keyed elements settle a total only by the seconds they could have added to the wall, as a replay with their baseline times would show.

## Out of Scope

The line that names their own movement, which is right as it is.

## Acceptance Test

The pair above exits 0 and still names the element; the same element on the critical path exits 4; the summed time read again reddens it.

## Outcome (round 309, 2026-12-25)

Codex reproduced it on PR 540, so it closes with the row that made it. The candidate is replayed as it ran and with each task of the changed elements at the time the
unchanged ones predict from its baseline; the difference is `shift_discount.rekeyed.wall_us`, and `_rekeyed_settle` reads it where it read their summed time.

Seventeen elements, sixteen unchanged in a chain, one re-keyed: beside the chain at 21 s, 0 s added, `no change beyond host speed`, exit 0, and still named;
at the end of the chain at 15 s, exit 4. The same where the candidate's analysis was published and not run again.

Price, `rekeyed_power.py 300`, equal hosts, default 1%, summed time and the replay: +25% on 30 + 5 fails 78% and 70%, on 60 + 5 of ~3 s 51% and 37%, on
290 + 10 29% and 28%. With nothing changed at most 5% of any cell's pairs fail by either.

| mutation | failed |
|---|---|
| summed time read again / the sign not asked / all of the total asked | red / red / red |
| no replay for a published analysis / the baseline replayed / one builder count for all | red / red / red |
| the two replays swapped / the times not changed / the machine's ratio left out of them | red / red / red |
| each task's baseline read from the candidate / every element's tasks changed | red / red |

Codex read the first version too: a share of the element's longest task was put on all its tasks, so an unchanged 40 s fetch beside a build grown by 50 s
read as 70 s added. `test_the_replay_changes_only_the_tasks_that_changed` holds that at 50 s.

Then every combination at once, 432 pairs against a schedule computed apart: beside the chain or in it, slower, faster or the same, one task or a fetch too,
pulled or gone, one element or three, one to four builders, noise each way or none. A faster element beside the chain let the replay hand a builder to
another element first, and four pairs were called improved by it. The figure is now the least that three dispatch orders say, 0 where two disagree on the way:
every verdict is right, and the seconds differ from the schedule in 6 pairs, all faster elements. `test_every_shape_of_change_settles_only_what_it_did_to_the_build`
keeps 144 of them.

| mutation | failed |
|---|---|
| one dispatch order / the most that any order says / an order that disagrees not heard | red / red / red |

A replay not run on two hosts reddened nothing, since nothing settles there; the condition is gone and the figure is given there too.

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

Codex reproduced it on PR 540, so it closes with the row that made it. `shift_discount.rekeyed.wall_us` is what the changed elements did to the build's
length, and `_rekeyed_settle` reads it where it read their summed time. It is read on the recorded schedule: each task keeps its place in the order and its
delay after what it waited for, its dependencies and a free builder, and the changed elements' tasks take the other run's time at the machine's ratio.
Slower elements are shortened in the candidate and faster ones in the baseline, so a run only ever shrinks and no dispatcher has to be guessed.

Seventeen elements, sixteen unchanged in a chain, one re-keyed: beside the chain at 21 s, 0 s added, `no change beyond host speed`, exit 0, and still named;
at the end of the chain at 15 s, exit 4. The same where the candidate's analysis was published and not run again.

**A replay came first and was wrong three times** (the Required Fix asked for one): it scaled an unchanged fetch with its build, it could hand a builder to
another element and call that the change, and it dropped a recorded delay. So the rule was read over every combination, 432 pairs against a schedule
computed apart: beside the chain or in it, slower, faster or the same, one task or a fetch too, pulled or gone, one element or three, one to four builders,
noise each way or none. Every verdict and every second agree. `test_every_shape_of_change_settles_only_what_it_did_to_the_build` keeps 144 of them.

**The recorded schedule was wrong once too**: with two builders, a task that came at 50 s beside a builder free from 10 s on moved when the other
builder's task got shorter. A task now moves only with what it waited for. One that stood ready beside a free builder for over a second, the log's
resolution, was held by something no run records, and its start stays; the saving is then smaller, and the gate reads as it did before `UX-3425`.
20,000 random runs against a schedule computed apart, one to five tasks shortened: 9,973 without such holds, every second equal, before and now;
10,027 with them, more saved than true in 3,681 before and 1,241 now. What is left is holds that ended while every builder was busy or a dependency
ran, which no run shows: of 15,435 runs without those, 7,675 were over by more than a second before and 58 now, each a hold within a second of a task's end.
Exit codes of `main` and of this on 1,296 pairs, seven ways each: none that failed passes.

Price, `rekeyed_power.py 300`, equal hosts, default 1%, summed time and now: +25% on 30 + 5 fails 78% and 71%, on 60 + 5 of ~3 s 51% and 43%, on
290 + 10 29% and 28%. With nothing changed at most 5% of any cell's pairs fail by either.

| mutation, each red | |
|---|---|
| what is read | summed time again; the sign not asked; all of the total asked; no schedule for a published analysis |
| which run | the runs swapped; faster elements read in the candidate; the ratio left out; every element's tasks changed |
| what held a task | no hold read; a free builder not seen, or only the last one; an early start; no tolerance, or 3 s; the session's start; the dependency |
| the schedule | the recorded delay dropped; dependencies not waited for; a builder not waited for; one builder count for all |

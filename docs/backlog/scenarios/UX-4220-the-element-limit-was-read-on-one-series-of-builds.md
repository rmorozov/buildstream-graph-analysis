# UX-4220: the per-element limit was read on one series of builds, so nothing says whether an enforcing pilot may use it

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-4143 | **Found by:** the batch of 2026-12-29 | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — a reading, not code

## Motivation

`UX-4140` found that `PILOT_ENFORCE=on` is not reasonable on reviews: the gate knows totals. `UX-4143` judges each element by its own history instead. Its limit, 1.15 times the expected work, was set on the 15 history builds
of that series. It gave no false alarm on 15 reviews and caught each of the 6 slowed by 50% or more, all on one target and one set of changes. Not read there:

- a class that builds the same set each time, a nightly;
- one small element that takes twice as long: replayed, 0 of 197 such cases pass the limit;
- every element slower together: replayed at twice the time, 0 of 15, for it looks like a slower machine.

## Decomposition

surfaces: `docs/audits/data/round-348/` (`series.json`), `docs/audits/data/round-344/rehearsal.py`, `.github/workflows/pilot-rehearsal.yml`, `docs/guides/pilot.md`
inputs: reviews that build 4 to 71 elements; nights that build one set of 59; one element slowed by a share of the build, one by a multiple of its own time, all of them, all by a compiler flag
track: judgement: what the readings say about `PILOT_ENFORCE`

## Required Fix

A second series on GitHub's free runners, which did not set the limit. 50 jobs of freedesktop-sdk `release/26.08`, target `components/xdg-desktop-portal.bst` (487 elements), none of the review changes used before:

| | history | unslowed | slowed |
|---|---|---|---|
| reviews, each builds what its change re-keys | 12 | 10 | 8 |
| nights, each builds the same 59 elements | 12 | 4 | 4 |

- **Slowed**: one element by 50% or 100% of the whole build (4 jobs); one small element to 2 or 3 times its own time (4); every element to twice its time (2); every C and C++ element by a GCC parameter that makes it collect garbage far more often (2).
  Each of these jobs first builds without the slowdown on the same machine, so the real slowdown of each element is known.
- **Verdicts**: from the stored captures, with the rule and the limit of `UX-4143` as it lands. The live jobs run 0.10.0's kit and only show that the builds are sound.
- The limit is not moved to fit this series.

**The rule, as given before any build was read:** red when the known elements took over 1.15 times what the last 15 builds of the class predict, with at least 10 builds and 3 known elements. An element at 1.75 times its usual time or more, 5 s over and
slower than all of 3 or more earlier builds, is named and fails nothing. The total is judged only against 3 or more builds of the same elements on the same kind of machine.

**Said before any build:**

1. At most 1 of the 10 unslowed reviews is red, and each of the three slowed by 50% or more is.
2. No unslowed night is red, and the one slowed by 50% is.
3. A small element at 2 or 3 times its time turns no job red and is named in each comment.
4. All elements slower together: no review is red. A night is, but only on a kind of machine that has built 3 earlier nights.

**The bar**, as in `UX-4140`: enforcing is reasonable for a class where at most 1 in 20 unslowed builds is red and each build slowed by 50% is. The 15 judged reviews of the first series count too, for they did not set the limit.

## Out of Scope

The rule and its limit (`UX-4143`). Overhead, read in `UX-4140`. A change to a compiler, cmake or python3, which does not fit a job.

## Acceptance Test

`docs/audits/round-348.md` has every job with its verdict, the four sentences answered right or wrong, and whether to enforce on reviews and on nights. [`pilot.md`](../../guides/pilot.md) says the same.

## Outcome

[`docs/audits/round-348.md`](../../audits/round-348.md) has each job. The rule is main's at `b2c03797a`, unchanged:

```text
$ python3 docs/audits/data/round-348/verdicts.py OUT
unslowed reviews     2 red of 9 judged (x1.19, x1.23)     series 1: 0 of 15      together 1 in 12, the bar is 1 in 20
slowed by 50%+       3 red of 3 (x1.29, x1.27, x1.73)     series 1: 6 of 6
unslowed nights      0 red of 4 (x0.98 to x1.00); each of 16 judged by the others in 5 orders: 0 of 80
night slowed by 50%  red, by the efficiency gate; its elements read x0.93
```

**Enforce:** not on reviews. On nights yes, once 10 builds are kept and 4 of them on the same kind of machine; one slowed night is thin evidence.

**The four sentences:** 1 wrong (2 of 10 red), 2 right (by another gate than the elements), 3 half right (none red, 2 of 4 named), 4 wrong for one review (the compiler flag is red at x1.16) and right for the nights.

**Why:** the wall time of an element follows how many build beside it, and that differs between reviews. From CPU seconds the same 24 reviews read 0.98 to 1.03 and the 9 slowed ones 1.18 to 1.40 (`by_cpu.py`): filed as `UX-4221`.

**Mutations:** none, no code of `bga` changed.

**Deviation:** 11 of the 12 history reviews finished: `9bd310a8` fails by itself with its change undone. The class needs 10. The live jobs ran 0.10.0's kit, as planned.

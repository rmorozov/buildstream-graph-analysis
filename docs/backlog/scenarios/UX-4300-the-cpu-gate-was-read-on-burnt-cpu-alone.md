# UX-4300: the review gate by CPU time was read on burnt CPU alone, so nothing says what it does with a lost `-j` or a wait

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-4221 | **Found by:** the batch of 2026-12-29, evening | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — a reading, not code

## Motivation

`UX-4221` lets CPU time fail a review: x1.10 of what the elements' history predicts gives 0 false alarms on 24 normal reviews and catches the 9 slowed by 50% or more ([round 348](../../audits/round-348.md)). Three things that number does not say:

- the 24 reviews are too few: none red out of 24 leaves a rate of up to 1 in 8 open (95%), and the bar is 1 in 20. That takes 59 with none red;
- nearly every slowdown burnt CPU, which CPU time sees by design. An element that waits, or that lost its `-j`, does the same work in more time;
- one night slowed by half is little to call nights safe to enforce on.

## Decomposition

surfaces: `docs/audits/data/round-352/`, `docs/audits/data/round-344/rehearsal.py`, `.github/workflows/pilot-rehearsal.yml`, `docs/guides/pilot.md`
inputs: reviews that build 4 to 95 elements; nights of one set of 59; an element without its `-j`, one that sleeps, one that burns CPU
track: judgement: what the readings say about `PILOT_ENFORCE`

## Required Fix

A third series on GitHub's free runners, on the target and the base commit of round 348, 35 jobs, no change set of an earlier series among them:

| | normal | an element lost its `-j` | an element waits | an element burns CPU |
|---|---|---|---|---|
| reviews | 20 | 4 | 4 | - |
| nights | 2 | 1 | 1 | 3 (50%, 50%, 25% of the build) |

- **A lost `-j`** is `notparallel: True` in the element, which BuildStream turns into one job. **A wait** is a `sleep` before its build: its own time once or twice more, or half of the whole build.
- **Each slowed job first builds without the slowdown** on the same machine. That build is a normal one, and counts as one: 8 more reviews here, and the 8 of round 348 that nothing has judged.
- **The history** is what the kit would have: the finished normal builds of both earlier series, the newest 15 for the elements, not this series' own.
- **Whole bundles** are kept, `plane2.json` included, those of the earlier series too: read back from GitHub before they expire.
- The verdicts are the kit's own command with the rule as `UX-4221` lands it. Nothing is tuned on this series.

**The rule, as given before any build was read:** red when the known elements took over 1.10 times the CPU time that the last 15 builds predict, with at least 10 builds. An element is named, and fails nothing, at 1.75 times its usual time by the clock, or 1.25 times by CPU, and 5 s over.

**Said before any build:**

1. At most 1 of the 28 normal reviews of this series is red, and at most 2 of all 60.
2. No review with a lost `-j` or a wait is red: CPU time does not see them.
3. The comment names the element in each of the 4 reviews with a wait, and in at least 2 of the 4 with a lost `-j`.
4. No normal night is red. Both nights slowed by 50% are, by any of the gates; the one by 25%, the lost `-j` and the wait only where 4 earlier nights ran on that kind of machine.

**The bar**, as in `UX-4140`: enforcing is reasonable for a class where at most 1 in 20 normal builds is red and each build slowed by 50% is. A slowdown that CPU time cannot see is no miss of the gate if the comment names it, and is said in the guide.

## Out of Scope

The rule and its limits (`UX-4221`). How much CPU the capture misses (round 353). Overhead, read in `UX-4140`.

## Acceptance Test

`docs/audits/round-352.md` has every job with its verdict, the four sentences answered right or wrong, and whether to enforce on reviews and on nights. [`pilot.md`](../../guides/pilot.md) says the same.

# UX-4143: a review is judged by its total time, whatever it built

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the rehearsal of `UX-4140`, 2026-12-28 | **Serves:** R4, R6 | **Topic:** guards | **Area:** bga | **Shape:** judgement | **Reading:** container

**Raises:** `bga/cli.py`, `bga/compare.py`, `bga/report/ci_comment.py`, `bga/report/text.py`, `bga/schemas.py`, `bga/next_steps.py`

**Guard:** `tests/unit/test_a_review_is_judged_by_its_elements.py`, `tests/unit/test_a_pilot_kit_runs_report_only.py`

## Motivation

The band is made of the totals of earlier builds of the class. A review builds what its change re-keys, 4 to 93 elements on the freedesktop-sdk series of `UX-4140`, so the totals run from 228 s to 4700 s with nothing wrong. A gate on them is
either blind or false. Three of the six changes slowed by 50% or more passed, one of them from 717 s to 1456 s: an earlier wide build had taken longer. The first form of `UX-4160` (PR 588 at 80883c5ea) caught that one, and failed four unslowed reviews that built more than the band's members.

Each element against its own earlier times does separate them. `docs/audits/data/round-344/by_element.py` takes the usual time of each element from the 15 finished history builds, takes the machine's speed as the median ratio of the elements, so
all five CPU models count, and divides the build work by what that predicts:

```text
15 unslowed reviews                       0.76 to 1.08
slowed by 10%                             0.98
slowed by 50%                             1.25, 1.28, 1.45
slowed by 100%                            1.54, 1.57, 1.84
one of 4 elements, 2 with a history       not judged
```

A limit between 1.1 and 1.2 has no false alarm here and catches each slowdown of 50% and more. It was read off the same builds, so it is a direction and not yet a measured rate. `bga` has the parts: `bga/shift.py` judges the re-keyed elements against the
unchanged ones, but in one pair and not over a history (`UX-3425`).

## Decision

```text
Route:     `--elements-from-class [N]`, beside `--band-from-class`: the elements' summed time over what their own history predicts on this machine, limit x1.15.
           The total is judged only by a band of builds that built the same elements. The pilot kit passes both, and its fixed 1% rule goes
Why:       the machine's speed is the median ratio of the elements, so all CPU models share one history; the limit is the first 5% step over the worst history build
Fewest:    10 earlier builds and 3 known elements; 2 s an element. Below them the gate says `not applied`, and that this is not a pass
Named:     an element at x1.75 or more, 5 s over, in 3 earlier builds and slower than in each: named, and fails nothing
Rejected:  a new meaning for `--band-from-class`: a class that builds one set is judged better by its total, which sees every element slower at once
           failing on one element: 3 of 15 history builds hold one that stands out with nothing wrong
           the 1% rule where the band refuses: one build against one
Price:     a class needs 10 builds, where the band needed 4; a review of one or two known elements is not judged
```

## Decomposition

surfaces: `bga/compare.py`, `bga/shift.py`, `bga/counted.py`, `bga/cli.py`, `bga/report/ci_comment.py`, `examples/ci/bga-pilot.sh`, the guides
inputs: every element with a history; some; under three; a machine twice as slow; most elements slowed together; one slow element among many
track: judgement: the limit, the fewest elements, whether it is a new flag beside `--band-from-class`, and what is said where it does not judge

## Required Fix

A build of a class whose builds differ in what they build is judged by the time of each element it built against that element's own history. Its limit comes from builds that did not set it.

## Out of Scope

The order in which elements ran, and waits: this reads work and not wall time. A slowdown of every element at once, which it cannot tell from a slower machine.

## Acceptance Test

On the captures of this round: no unslowed review fails, each one slowed by 50% or more does. On a second series, which did not set the limit: the same count, printed. Mutation: the machine's speed is taken as 1.

## Outcome (round 347, 2026-12-29)

**The gap**, by `replay.py` on round 344's captures as they were built, `889c09d18`: of 16 reviews that nothing had slowed 8 were red, of 6 slowed by 50% or more 3 were.

**The limit**, from the 15 history builds alone, each judged by the other 14 (`python3 docs/audits/data/round-347/limit.py`):

```text
history, each judged by the other 14: 0.758 0.910 0.917 0.950 0.961 0.973 0.982 1.000 1.011 1.015 1.020 1.038 1.044 1.061 1.133

builds   history over    normal reviews over    slowed by 50% or more over   (150 draws)
     3          12.8%                   6.2%                         81.3%
     5          10.8%                   3.8%                         93.8%
    10           5.7%                   1.4%                         97.4%
    14           0.0%                   0.0%                        100.0%
```

**The same 23 reviews**, by the kit's command (`bga compare @class RUN --bundles KEPT --band-from-class 10 --elements-from-class 15` and both gates):

```text
                              reviews   exit 4   exit 5   not judged
nothing slowed                     16        0        0            1   7cd09efe, 2 of its 4 elements were built before
slowed by 10%                       1        0        0            0   x0.98
slowed by 50% or 100%               6        6        0            0   x1.25 to x1.84
```

The comment of `0dfe9dce-slow100`, which passed before:

```text
**REGRESSED** — 6 of 6 built elements have earlier times, and took x1.84 what those predict (+661.1s); the limit is x1.15
Wall-clock 1456.3s, baseline 408.5s. The total is not judged: fewer than 3 earlier builds on this kind of machine built the same elements.
Slower: `components/pygobject.bst` 732.7s, usually 55.5s on this machine (x13.20).
```

**What it does not see**, by the same script: every element at twice its time fails 0 of 16, and a comment line says that the median element took longer than in every earlier build. One element planted
at twice its time is named in 170 of 284 cases; the others are under 5 s over, seen in fewer than 3 builds, or were as slow once.

**Mutations**, each alone, red over the two guards:

```text
the machine's speed is 1                  6 failed   the history's speeds are 1               2 failed
the limit is 1.35                         6 failed   the limit is 1.05                        6 failed
one earlier build is enough               4 failed   one element is enough                    1 failed
only this host's history                 10 failed   other settings count                     1 failed
nothing stands out                        1 failed   every slower element is named            1 failed
the machine's line is never said          1 failed   the text report is silent                1 failed
the gate does not ask                     2 failed   the threshold is not passed on           1 failed
one work, asked one way                   1 failed   one work, up to 5%                       1 failed
the band takes other work                 1 failed   the total is judged anyway               3 failed
the baseline is of any work               1 failed   the baseline is of this host alone      10 failed
a window of 9 is taken                    1 failed   the kit does not ask for elements        7 failed
the kit calls it `band`                   2 failed   the kit enforces the band alone          1 failed
a pass is claimed for the whole build     2 failed   `--baseline-run` is taken beside it      1 failed
the text keeps the total's verdict        3 failed   the median is said of all elements       1 failed
the next step is of the total             2 failed
```

The outside review of `3e3879185` found the last two: an element was named "though the build as a whole passes" where the total failed, and builds picked by `--baseline-run` judged the total without being asked what they built.
The review of `3f5c54695` found that the text report said `IMPROVED` where the elements failed the build, and that the machine's line spoke of all elements where half of them can set the median. The next step had the first fault too.
"Every slower element is named" was green at first; the guard gained a case.

**Deviation:** the acceptance test's second series is not here. The limit was fixed and given to that series' thread before its verdicts were computed, and round 348 prints the count. Until then the guide says that this is one series.
The judging is a module of its own; what the six files grew by is the flag, the reasons, the row, the lines of text, the next step and the declared block.

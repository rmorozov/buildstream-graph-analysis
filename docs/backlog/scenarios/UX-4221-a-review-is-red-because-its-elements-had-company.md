# UX-4221: a review is red because its elements built beside more others than usual

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-4143 | **Found by:** the second rehearsal, `UX-4220`, 2026-12-29 | **Serves:** R4, R6 | **Topic:** guards | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_cpu_time_judges_a_review.py`

**Raises:** `bga/by_element.py`, `bga/bundle.py`, `bga/cli.py`, `bga/schemas.py`: the second reading, the bundle's Plane 2 report, the flag's reach and the five new keys.

## Motivation

`UX-4143` compares each element's wall time with its own history. That time also depends on how many elements build beside it. In a review that differs from build to build, so 2 of the 9 judged unslowed reviews of
[round 348](../../audits/round-348.md) are red, and with series 1 2 of 24, where the bar is 1 in 20. In `58cdabf4`, `gtk3` took x1.54 beside 2.6 elements on average, where it usually has 1.4 to 1.8.

The capture knows each element's CPU seconds, which do not depend on the company. The same rule fed with them:

```text
$ python3 docs/audits/data/round-348/by_cpu.py
                       wall             CPU
history, series 1      0.76 to 1.13     0.97 to 1.06
history, series 2      0.83 to 1.30     0.98 to 1.06
unslowed, both         0.76 to 1.23     0.98 to 1.03
slowed by 50%+, both   1.25 to 1.84     1.18 to 1.40
```

The first 5% step over the worst history build of series 1 is 1.10: 0 of 24 false alarms and 9 of 9 caught.

## Decomposition

surfaces: `bga/by_element.py`, `bga/compare.py`, `bga/report/ci_comment.py`, `bga/report/text.py`, `bga/schemas.py`, `docs/guides/pilot.md`
inputs: a class with CPU times, one without (Plane 2 off, or bundles of an older `bga`), a mix of both; an element slowed by computing, by waiting; an element the hook saw only in part
track: judgement: what fails a job where CPU time and wall time disagree

## Decision

```text
Route:     both times are judged by one rule with its own limits. CPU time gives the verdict where this build and 10 earlier ones have it for 3 known
           elements; the clock's reading is kept beside it, names elements and fails nothing. Otherwise the clock gives the verdict as before, with why
Limits:    the first 5% step over the worst of the 15 history builds of series 1, each judged by the other 14: x1.10 for a build (worst x1.059),
           x1.25 for naming one element (worst x1.22 at 5 s over)
Left out:  the CPU times of an earlier build whose ptrace spine was set otherwise, for a spine sees processes that the hook does not;
           of an element that the hook measured nothing of, or missed over half of (the kernel's own count, where a report has it);
           all of them, where such elements hold more than half of the time
Rejected:  a build is red where either time is: that keeps the clock's false alarms
           one figure of both: a reader could not tell work from waiting, which are looked for in different places
Price:     a slowdown that uses no CPU no longer fails a review; it is named at x1.75
```

## Required Fix

The element gate judges by CPU time where the build and enough of its history have it, with a limit set for CPU time, and says which of the two it judged by. Kept bundles hold what the capture measured, so a class needs no new captures. An element that is
slower by the clock and not in CPU time is still named, because waiting is invisible in CPU time.

## Out of Scope

The total, which judges a class that builds one set. Every element slower at once: that is the machine to this rule in CPU time too.

## Acceptance Test

On the stored captures of rounds 344 and 348, by the kit's own command: at most 1 of the 24 judged unslowed reviews is red and each of the 9 slowed ones is. A class without CPU times gets today's verdict. Mutation: wall time fed to the CPU limit (red on `58cdabf4`).

## Outcome (round 351, 2026-12-29)

**The gap and the close**, by the kit's own command over the complete bundles that the kit had kept in rounds 344 and 348 (`docs/audits/data/round-351/verdicts.py`, 35 s). `--no-cpu` leaves the judged build's Plane 2 report out, which gives the verdicts of `79eccb311`:

```text
                                  judged   red by the clock   red by CPU time
reviews, nothing slowed               24                  2                 0   2 more have 2 known elements, not judged
reviews, slowed by 50% or 100%         9                  9                 9   x1.18 to x1.40
reviews, one small element slowed      3                  0                 0   3 of 3 named; by the clock 2
reviews, a compiler flag               1                  1                 1
nights, nothing slowed                 4                  0                 0
```

The red review of the Motivation now says:

```text
| Element times | pass | x1.03 of the expected CPU time, limit x1.10 |
By the clock alone, much slower than in each earlier build: `components/gstreamer-plugins-base.bst` 210.5s, usually 93.2s on this machine (x2.26).
```

**Old bundles** count: those builds ran the kit of 0.10.0 or before it, and `git diff v0.10.0 79eccb311 -- bga/bundle.py tools/bst_native_build_tracer.py tools/native_trace` is empty. **Price:** reading 15 earlier builds' reports adds 1.1 s to a comparison of 1.6 s; one is 8 MB.

**What it does not see.** A wait or a lost `-j` fails nothing and is named by the clock, planted in 344 elements at twice their time and named in 271 (`cpu_check.py` of the plan). An element that builds with Go or links with `lld` is hardly measured: round 353 read 1.0 s of 27.3 s for a Go build. Where a report says how much was missed such an element is left to the clock.

**Mutations**, each alone, red over the guard and `UX-4143`'s:

```text
the clock is fed to the CPU limit         8 failed   the limit is 1.15                          5 failed
the limit is 1.05                         4 failed   an element is named at 1.75                3 failed
one earlier build with CPU is enough      2 failed   the spine setting is not asked             1 failed
no spine row is a setting of its own      1 failed   a small measured share is enough           1 failed
the share is of the judged elements       1 failed   an unmeasured process is zero CPU          2 failed
unreliable names are read                15 failed   a broken report ends the comparison        1 failed
the clock is silent beside CPU            2 failed   the clock names an element again           1 failed
built elements are of CPU alone           1 failed   the judged share is of CPU                 1 failed
the machine line is of CPU alone          1 failed   the machine line is of the clock alone     2 failed
the row does not say the clock            3 failed   the line does not say the clock            4 failed
the threshold skips CPU                   1 failed   the threshold is not passed on             2 failed
a bundle's report is not opened           1 failed   a bundle gives an empty report             1 failed
`--candidate-plane2` is not read          1 failed   what was missed is not asked               1 failed
a tenth missed is too much                1 failed
```

"A bundle gives an empty report" was a real fault of the first draft: a listing's reader puts an empty file for each Plane 2 report, and every history had 0 builds with CPU times.

**Deviation:** none from the acceptance test. The filing said that the stored captures hold no CPU times; round 352 found the complete bundles still on GitHub. 24 reviews without a false alarm do not show a rate under 1 in 20, so the guide still says not to enforce on reviews.

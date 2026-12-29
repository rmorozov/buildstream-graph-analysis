# UX-4160: a slow change built twice passes the class gate, and its comment can say IMPROVED

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** walk seed 13, finding 1 (2026-12-28) | **Serves:** R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Raises:** `bga/cli.py`, `bga/compare.py`, `bga/counted.py`, `bga/run_store.py`, `bga/report/ci_comment.py`

**Guard:** `tests/unit/test_a_past_build_counts_by_one_rule.py`

## Motivation

On real BuildStream 2.8.2 builds, `bga compare --band-from-class --fail-on-regression` passed a build of 41.60 s against 30.29 s, over a band of 24.10 to 35.89 s,
because an earlier build of the same slowed element had taken 43.6 s. The same members as `--baseline-run` exit `4`. With `@class`, which the pilot kit
passes, the slow build is the baseline too. Five builds of 98 to 102 s, then these, on `acd1462e9`:

```text
earlier slow    candidate    exit    comment
none            140 s        4       REGRESSED (+37.3%)
140.2 s         140 s        0       IMPROVED (-0.1%)
139.8 s         140 s        4       REGRESSED (+0.1%)
140.2, 100 s    140 s        0       WITHIN THE BASELINE SET'S OWN OBSERVED RANGE (+40.0%)
```

One slow build among the last ten halves what the gate catches: a change of +20% fails 50.2% of the time where it failed 100% (noise of 1%, 4,000 simulated builds,
[`repeat.py`](../../audits/data/round-345/repeat.py)).

## Decision

```text
Route:     where a build inside the band built all the elements that this one did, the class gate fails what is over the band, whatever an earlier build took;
           `@class` passes over a slow build by the same test; no verdict is `improved` over the band
Why:       `UX-170` withheld that region because its runs are of one commit, so their range is noise. A class's runs are of many commits, and one can be slow for a cause
Rejected:  the same without the test of the work: on `UX-4140`'s 16 unslowed reviews it was red on 12, and main on 8; the four built more than the band's builds
           asking for two earlier builds as slow: a third run of the change passes a third of the time
           leaving slow builds out of the band: a slowdown that was accepted would never become the norm
Price:     after an accepted slowdown about five builds of a window of ten fail; false alarms 4.0% to 6.2% (noise 2%, 5% of builds slowed by the machine)
```

## Decomposition

surfaces: `bga/compare.py`, `bga/cli.py`, `bga/counted.py`, `bga/run_store.py`, `bga/report/ci_comment.py`; `docs/guides/cli.md`, `docs/guides/ci-comment.md`
inputs: the slow build is the newest, an older one, one of two, most of them; the caller names it; the candidate is not slow; it built more; a trace cannot be read
track: judgement

## Required Fix

A slow change fails the class gate each time it is built, where the band shows the same work done faster, and is compared with a build that was not slow. The comment never calls it improved, and says that an earlier build took as long.

## Out of Scope

`--baseline-run`, whose gate reads the percentage; the verdict's words for the disputed region; the store's trend.

## Acceptance Test

The table above exits `4` in each row; a build of 100 s after a slow one exits `0`; so does one of 140 s after six as slow. Mutations: the baseline is the newest again;
the disputed region excuses again; the sign of the difference decides over the band.

## Outcome (round 345, 2026-12-28)

The table of the Motivation, by the same script on this branch, and the walk's real builds:

```text
earlier slow    candidate    before    after
none            140 s        4         4       REGRESSED (+37.3%)
140.2 s         140 s        0         4       WITHIN THE BASELINE SET'S OWN OBSERVED RANGE (+37.3%)
139.8 s         140 s        4         4       REGRESSED (+37.3%), +0.1% before
140.2, 100 s    140 s        0         4       WITHIN THE BASELINE SET'S OWN OBSERVED RANGE (+40.0%)
140.2 s         100 s        0         0       NO SIGNIFICANT CHANGE (-2.0%), -28.7% before
real builds     41.60 s      0         4       band 24.10 .. 35.89 s
```

The gate's line and the comment add "an earlier build of its class took as long, which does not excuse this one: a faster one built the same".

The rule alone where all builds do the same work, 4,000 simulated builds each, window 10, `band` is the rule of this row:

```text
noise tail change  earlier-slow     now   band
  1%   0%  +20%   1            50.2% 100.0%
  2%   5%  + 0%   0             4.0%   6.2%
  2%   5%  +20%   1            36.3%  99.4%
  5%   5%  + 0%   0             4.9%   6.5%
  5%   5%  +20%   1            30.7%  60.5%
```

Real builds: published freedesktop-sdk captures, judged by the kit's command (`replay.py` of `UX-4140`), main `29992d7d7` beside this branch. Every exit code and both gates are the same; `@class` chose another baseline in 3:

```text
                                                                    judgements   wall-clock gate red, before and after
20 reviews of the rehearsal in the order they were built                    20    5
9 incremental builds, one CPU model, five random orders                     45    2
14 incremental builds, any host, two of them LLVM, five random orders       70    6
```

So on reviews that build different sets it changes nothing: a review slowed by 100% (`0dfe9dce-slow100`) still passes, and unslowed ones still fail. The total is a poor judge there on either version.

What a run built is read by the analysis's own `load_trace`, once for each run (three Codex findings on PR 588: traces decoded again and again, then a private
reader that believed one cut behind a whole span and saw no build in a Chrome trace). 1,500 tasks take 0.01 s and 1 MiB, 100,000 take 0.85 s and 101 MiB, one trace at a time.

**Mutations:**

```text
any work is the same work                 3 failed   a slow build of the band shows it too    1 failed
an unread trace built nothing             2 failed   the disputed region excuses always      10 failed
improved over the band                    1 failed   the work is asked only in the region     1 failed
@class passes over any slow build         1 failed   @class takes the newest                  6 failed
a slow build shows @class the work        1 failed   a file written again keeps its answer     3 failed
a trace cut short is believed             3 failed   a run is read each time                  1 failed
```

**Deviation:** the first version, on PR 588 to `80883c5ea`, did not ask what was built; the rehearsal showed its price. The headline keeps `UX-170`'s words, as a
gate on `--baseline-run` does, so the comment can say "within the observed range" beside `FAIL`; the added sentence says why.

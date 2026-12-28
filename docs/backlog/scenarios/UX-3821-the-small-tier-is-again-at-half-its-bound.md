# UX-3821: the small tier is again at half its bound

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the daily timing job, red in 3 of its last 5 scheduled runs; round 328 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** none — `tools/dev_small_tier.py` in the daily timing job reads CI's record

## Motivation

A new test file joins the small tier by default. `UX-3710` moved nine files out on 2026-12-25; one day later the tier is 57 s from the line at which the
daily job reds, and it grew by about 150 s a day:

```text
CI's record at     2026-12-24 00:17    2026-12-25 04:52    2026-12-26 09:10
small tier                   828 s             1,039 s             1,143 s        half the 2,400 s bound is 1,200 s
```

The job was red for this on 2026-12-25 (1,721 s, before `UX-3710`), and on 2026-12-23 its single-process run passed 2,400 s at 74% of the tier.

## Decomposition

surfaces: `tests/tiers.py`
inputs: CI's record
track: mechanical

## Required Fix

The files of 5 s and more leave the tier, not only those of 15 s, so that it stays under its line for more than a day.

## Out of Scope

The bound. A rule that places a new file by its measured seconds.

## Acceptance Test

`dev_small_tier.py` prints a sum well under 1,200 s.

## Outcome (round 328, 2026-12-26)

**Premise:** held. 7 files of 15 s and more went to the large tier and 57 of 5 s and more to the medium one, by CI's record of 2026-12-26 (`81932fdbf`).

```text
$ python tools/dev_small_tier.py
small tier: 910 files, 1143s on CI's record; half the 2400s bound is 1200s       before
small tier: 846 files, 480s on CI's record; half the 2400s bound is 1200s        after
```

| # | mutation | reddened |
|---|---|---|
| M1 | a file listed in both tiers | `test_no_file_is_in_two_tiers` |

**Deviation:** the seconds are CI's, not timed alone here. At the present growth the tier meets its line again in about five days.

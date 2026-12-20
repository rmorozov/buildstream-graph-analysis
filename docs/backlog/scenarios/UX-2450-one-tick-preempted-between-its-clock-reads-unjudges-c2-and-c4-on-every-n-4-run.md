# UX-2450: one tick preempted between its clock reads unjudges C2 and C4 on every N 4 run

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 236's re-sweep, 2026-12-20: on `topo-617e54c8c126` every N 4 run read C2 and C4 `unjudged` ("cannot be placed on the meter's clock") | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_every_modelled_capture_is_checked_for_six_invariants.py

## Motivation

`checks.clock_offset` joins the meter's clock to the ledger's and bst's on the median of wall less mono over the
tick rows, and refuses the join when the min-max spread reaches 50 ms. A tick preempted between its two clock reads
is one outlier, and at N 4 the meter is late often (lateness max 100-166 ms):

```text
meter        ticks  min-max spread  p1-p99 spread  ticks > 5 ms off the median
n4-s1-c4     4112   181.1 ms        5.28 ms        39
n13-s1-c4     696    22.8 ms        6.69 ms         8
n32-s1-c4     585    14.2 ms        4.01 ms         4
```

The instrument reads the worst preemption, not a clock that disagrees, so C2 and C4 judge nothing at N 4.

## Decomposition

surfaces: `tools/vcpu/checks.py` (`clock_offset`)
guards: one outlier tick keeps the join; a spread held by more than 1% of ticks refuses it
gap: a min-max over thousands of ticks reads the worst scheduling delay
track: bounded

## Required Fix

Read the spread over p1..p99 of the ticks; the offset stays the median.

## Out of Scope

Moving the meter's two clock reads closer together.

## Acceptance Test

A tick list with one 180 ms outlier joins at the median; 13 of 400 ticks off by 200 ms refuse it; the min-max
spread put back reddens the first.

## Outcome (round 236, 2026-12-20) — 🟢 Done

**Premise:** held, on the Motivation's table (the first family of round 236's first sweep, before the fix).

### The gap, measured

```text
topo-617e54c8c126, N 4 off/auto/patched: C2 "control rows cannot be placed on the meter's clock" x2,
C4 "the bst log's stamps cannot be placed on the meter's clock" x3     (meter n4-s1-c4: min-max 181.1 ms)
```

### After

```text
round 236's sweep, 54 normal runs: C2 and C4 unjudged only on the 8 harness-refused runs; none for the clock
$ pytest -q tests/unit/test_every_modelled_capture_is_checked_for_six_invariants.py -k clock
2 passed
```

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | the min-max spread put back | 1 of 2 (`test_a_tick_preempted_between_its_clock_reads_is_an_outlier_not_a_drifting_clock`) |

### Deviation from the Required Fix

None.

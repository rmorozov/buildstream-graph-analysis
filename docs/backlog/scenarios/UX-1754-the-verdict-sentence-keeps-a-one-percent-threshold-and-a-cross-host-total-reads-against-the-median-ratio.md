# UX-1754: `cli.md`'s verdict says a 1% change in the total is the significance threshold, and `UX-1579` reads a cross-host total against the median element ratio, so a +0.0% total reads REGRESSED

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** architecture review 46, 2026-12-05 | **Serves:** a reader of a cross-host `bga compare` verdict, and of the gate beside it | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard reads the verdict sentence against `compare.py`'s `_host_adjusted_kind`

## Motivation

`cli.md:1279` (and `README.md:143`, `ci-comment.md:162`, `json-contracts.md:315`) name `no change beyond host speed` and
keep "a >=1% change in total build duration, relative to the baseline, is the significance threshold".
`compare.py:1485-1492` (`_host_adjusted_kind`, `UX-1579`) reads the total against `median_ratio x baseline` whenever
`host_comparison.status == 'different'`, so improved, regressed and no significant change can all reverse; `compare.py:1946-1952`
keeps the gate on the raw total. No guide says either.

```text
$ python3 xhost2.py   # two run dirs from test_a_cross_host_verdict_reads_against_the_median_ratio.py's helpers:
                      # five elements x0.5, e0 4s -> 14s, hosts differ; total 24.00s -> 24.00s
Verdict: REGRESSED
  the hosts differ; total x1.000, median element x0.500 - 12.00s slower than the median predicts
  Not a verdict, for reference only: total duration +0.00s, +0.0%, 24.00s -> 24.00s
$ bga compare base cand --fail-on-regression --allow-cross-host; echo $?
0
```

## Decomposition

surfaces: `docs/guides/cli.md:1279`, `docs/guides/ci-comment.md:162`, `docs/guides/json-contracts.md:315`, `README.md:143`
guards: none
gap: none — `_host_adjusted_kind` answers it in the code; the guides are the gap
track: judgement

## Required Fix

A paragraph under `cli.md`'s verdict sentence: across hosts the total is read against the median element ratio's
prediction (`UX-1579`), the verdict can reverse the raw sign, the line under it says so (`UX-1689`), and the gates read
the raw total; one clause each in `ci-comment.md` and `json-contracts.md`'s `verdict` row; the 1% sentence qualified "on one host".

Review 68 adds one: `ci-comment.md` still says durations are "**not** normalised across hosts", beside a verdict that takes the shared
ratio out (`UX-1579`). And `UX-3424` moved the gate, so read all of this again on the tree as it is then.

## Out of Scope

Whether the gate should read the host-adjusted verdict: a product call.

## Acceptance Test

A guard reads the paragraph's `UX-1579` clause against `_host_adjusted_kind`'s call site; deleting the paragraph reddens it.

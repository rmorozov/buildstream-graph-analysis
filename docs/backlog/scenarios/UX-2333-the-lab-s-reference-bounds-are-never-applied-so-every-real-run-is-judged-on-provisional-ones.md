# UX-2333: the lab's reference bounds are never applied, so every real run is judged on provisional ones

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** lane L's real-bst runs, 2026-12-19: 5 of 13 normal runs refused on lateness or drift (N 4 off: lateness p99 130.5 ms, max 140.5 ms against 10 and 100); round 230's sweep, 22 of 54 runs refused | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_the_lab_judges_on_its_reference_bounds.py

## Motivation

`lab.BOUNDS` is marked provisional "until three reference repeats set 2 x the largest p99", and `reference_bounds()`
exists, but nothing calls it: every run on real bst is judged on the provisional numbers. On this 4-core container
the meter's own tick lateness reads 16-190 ms at N 4 and 13 on a quiet host (load 0.5-0.8), so whether a run is
judged at all depends on a bound nobody measured.

Round 230's sweep (6 families, seed 1, N 4/13/32, off/auto/patched, `sweep/*/lab.json`): 21 passed, 11 unjudged
(C3 only, UX-2335), 22 refused, 0 failed. The refusals: 12 lateness (9 of them at N 4), 9 `sensor_drift`, 1 host not
quiet. Every drift refusal read 0.933-0.949 against `drift_share` 0.95, one to four misses in 15-78 compared rows,
while passing pool runs read 0.955-1.0: the bound sits inside the spread. Every `off` run compared 0 rows and read 1.0
`pass`, a verdict on nothing.

## Decomposition

surfaces: `tools/vcpu/lab.py` (`main`, a `--reference R` that runs R repeats first and judges the rest on their bounds)
guards: a plan with `--reference 3` judges its runs on `reference_bounds` of the three, and lab.json names the bounds it used
gap: the measured-bounds path is written and never wired
track: judgement

## Required Fix

Wire `reference_bounds`: `--reference R` runs R off-arm repeats at the plan's smallest N, takes 2 x the largest p99 per
timing check, writes the bounds into lab.json, and judges every later run on them; `lateness_max_ms` joins the list.
`drift_share` needs a pool-arm reference (an `off` run has no control rows), and a drift check that compared no
rows reads `n/a`, never `pass`.

## Out of Scope

Moving the meter off the build's CPUs; the C4 per-element overhead (PER_ELEMENT_S).

## Acceptance Test

With `--reference 3`, lab.json carries `bounds` from the three repeats and each later run's harness reads them;
with the call removed, the provisional bounds come back and the guard reds.

## Outcome (round 236, 2026-12-20) — 🟢 Done

**Premise:** held. `reference_bounds` had no caller; every real run was judged on the provisional numbers.

### The gap, measured

```text
$ grep -n "reference_bounds(" tools/vcpu/*.py          # on main 5e09bdf53
tools/vcpu/lab.py:216:def reference_bounds(runs) -> dict:
round 230's sweep (6 families x N 4/13/32 x off/auto/patched, seed 1): 21 passed · 11 unjudged · 22 refused · 0 failed
```

### After

```text
$ python3 -m tools.vcpu.lab TOPO --out sweep --cores 4,13,32 --arms off,auto,patched --seeds 1 --repeats 1 --reference 3
54 normal runs: 46 passed · 8 refused · 0 unjudged · 0 failed     (reference runs: 36, 30 min for the six families)
refused: start_lag 4 · lateness p99 2 · lateness max 2 · done-to-EOF 1 · sensor_drift 1 (one run can name two)
bounds per family: lateness p99 12.0-60.2 ms, max 17.0-330.2 · start_lag 9.7-17.9 · drift 0.830-0.957
```

lab.json carries `bounds` (`source`, `values`, the runs read); each later run's harness `bound` is the reference's.
`--reference R` runs R repeats on `off` at the smallest N and on the first pool arm at the largest, first. A drift
check that compared no rows reads `n/a`: the 18 `off` runs no longer read `pass` on nothing.

### Mutations verified red and reverted (7)

| # | mutation | reddened |
|---|---|---|
| A1 | `settle_reference` not called before the first later run | 2 of 10 |
| A2 | `judge` drops `bounds` from `harness_checks` | 1 of 10 |
| A3 | `lab.json` drops `bounds` | 2 of 10 |
| A4 | `lateness_max_ms` off the reference list | 1 of 10 |
| A5 | drift from the pool reference not applied | 2 of 10 |
| A6 | drift miss not floored at one row in those compared | 1 of 11 |
| A7 | a drift check on no rows reads `pass` | 1 of 10 |

### Deviation from the Required Fix

The pool-arm reference runs at the largest N, not the smallest: the first family's N 4 reference read drift
0.994-1.0 and set 0.988, which refused 4 of 4 pool runs at N 13 and 32 (0.896-0.966). The guard stages runs
rather than starting bst; the sweep above is the real reading.

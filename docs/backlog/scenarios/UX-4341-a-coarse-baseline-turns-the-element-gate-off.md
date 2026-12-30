# UX-4341: one short earlier build turns the element gate off for the next review

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** walk seed 14, finding 1 (2026-12-30) | **Serves:** R4, R6 | **Topic:** guards | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_coarse_baseline_leaves_the_element_gate_on.py`

**Raises:** `bga/compare.py`, `bga/cli.py`, `bga/report/ci_comment.py`

## Motivation

On real BuildStream 2.8.2 builds a review whose elements used 1.84 times their usual CPU time passed. The comment's headline was REGRESSED and the exit code `0`:

```text
$ bga compare @class @last --elements-from-class --band-from-class --fail-on-regression --format ci-comment
**REGRESSED** — 3 of 3 built elements have earlier times, and took x1.84 the CPU time that those predict (+7.5s); the limit is x1.10
| Element times | not applied | low confidence: the baseline run's confidence is below the 'high' band — not a pass, the gate fails open |
Warning: --fail-on-regression not applied - the baseline run's confidence is below the 'high' band ... (failing open, exit 0)
```

`@class` takes the newest build of the class as the baseline. That one had taken 4.7 s, much of it in no task, so its confidence was 0.70. The elements are not judged by it but by 15 builds of the class, so its confidence says nothing about their verdict.

## Decision

```text
Route:     where the elements were judged and the baseline's confidence is the only reason to stop, the element gate is read; every other gate on the pair stays open
Why:       the baseline gives the total and the occupancy, and nothing to the elements' verdict
Rejected:  the candidate's confidence too: it is of the build that is judged, and a part of its time is in no task
           `@class` passes over a coarse build: the total's baseline would change for every user of `@class`
```

## Decomposition

surfaces: `bga/compare.py` (`gate_stop`), `bga/cli.py`, `bga/report/ci_comment.py`; `docs/guides/ci-comment.md`
inputs: the baseline is coarse, the candidate, both; the elements fail, pass, or have no history; another gate is asked for; `--fail-on-low-confidence`
track: judgement

## Required Fix

The element gate fails a build by its elements whatever the confidence of the baseline, and the warning and the comment name only the gates that were not read.

## Out of Scope

The confidence itself; the gates on the total and on efficiency.

## Acceptance Test

The build above exits `4`. A build as usual after a coarse one exits `0` and its row says `pass`. No verdict of the three real series changes. Mutations: the pair's stop as before; any low confidence leaves the gate on.

## Outcome (round 354, 2026-12-30)

The pair of the Motivation, on this branch:

```text
$ bga compare @class .bga/runs/20261230T095432Z/run --elements-from-class --band-from-class --fail-on-regression --format ci-comment
Regression gate FAILED: 3 of 3 built elements have earlier times, and took x1.84 the CPU time that those predict (+7.5s); the limit is x1.10. Slower, in CPU time: `d.bst` 10.5s, usually 3.0s on this machine (x3.53).
| Element times | FAIL | x1.84 of the expected CPU time, limit x1.10 |
| Wall-clock regression | not applied | low confidence: the baseline run's confidence is below the 'high' band — not a pass, the gate fails open |
exit 4
```

How often it was open: of the 151 bundles of rounds 344, 348 and 352, three are under 0.8. Two of those builds had failed; the third built for 11 s (0.33). So it is rare where builds take minutes. The table of round 352 is the same, byte for byte:

```text
$ PYTHONPATH=. python3 docs/audits/data/round-352/verdicts.py BUNDLES | diff - verdicts.txt && echo same
same
```

**Mutations** (6 cells):

```text
the pair's stop as before                 2 failed   the exit code asks nobody            1 failed
any low confidence leaves it on           1 failed   the pair is judged on                3 failed
a history that judged nothing counts      1 failed   the warning names the whole gate     1 failed
the row is overwritten                    2 failed   the comment says no gate reads       1 failed
```

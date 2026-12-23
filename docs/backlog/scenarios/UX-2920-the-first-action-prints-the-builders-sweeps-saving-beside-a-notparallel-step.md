# UX-2920: the first action prints the builders sweep's saving beside a `notparallel` step

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the `bga view` design review, round 266, 2026-12-23 (`/mnt/project-files/view-ui-review/round-266/`) | **Serves:** R1, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_advice_follows_the_diagnosis.py`

## Motivation

On page N the first action reads "Remove `notparallel` from m165.bst or raise its job count before raising anything",
"replays 60.1 s shorter". `m165.bst` built for 2.0 s of a 330 s run. All 42 pinned elements together built for 37 s of
the 1,312 s of build time. The 60.1 s is the builders sweep's saving, 328.25 s less LB_cpu 268.1 s: `_builders_actions`
(`bga/findings.py`) takes its sentence from the capacity finding's step and its figure from
`sweep_curve.replayed_delta_us`. `UX-2842` capped the figure and left it on the wrong sentence.

F, L, D: freedesktop-sdk captures 50603910266, 47211049173, 46757126385; S: `bga gen-synthetic --store --seed 1 --layers 40
--width 60 --workload binaries`; N: the 300-element project, 4 builders x 4 jobs on 4 cores. Page code: PR 470 at `8eaa1ca87`.

## Decomposition

surfaces: `bga/findings.py`'s `_builders_actions`, the page's hero, the text report's first action
inputs: a run with pinned elements, one without, one where the sweep saves nothing
journey: what do I fix first
gap: a step and a price from two different fixes are printed as one

## Required Fix

A figure is printed only beside the change it was replayed for. A `notparallel` step is priced on the pinned elements,
or carries no price, and it leads only when it is worth more than the next row.

## Out of Scope

Modelling how much faster an element runs at a wider job count.

## Acceptance Test

On a planted core-bound run with one 2 s pinned element, no action naming it prints more than its own build time;
pairing the sweep's figure with that step again reddens it.

## Outcome (round 267, 2026-12-23)

`$N` is the round 266 review's 300-element run at 4 builders x 4 jobs on 4 cores, 330 s; before is `8eaa1ca87`, after is this commit.

```text
$ bga analyze $N --format json | jq -c '.headline.top_actions[]'
before  {"step":"Remove `notparallel` from m165.bst ...","replayed_delta_us":60144483}   then m089.bst, m051.bst
after   {"element_uid":"m089.bst","replayed_delta_us":19300000}   then m051.bst 14000000, m177.bst 13250000
```

`_capacity_fixes` holds one record per fix: its step, its own replayed saving, its command. The pinned elements are priced by a
replay with their builds instant, and the figure ranks them; on `$N` that puts them below the third element. A builders step is
priced at the count it names, where it was priced at the sweep's knee.

`python -m pytest -q tests/unit/test_the_advice_follows_the_diagnosis.py` prints `15 passed`; under each mutation:

| mutation | first red |
|---|---|
| the pinned step takes the sweep's figure | `test_a_pinned_elements_step_is_priced_on_the_pinned_element` |
| fixes lead whatever they are worth | `test_the_first_action_is_the_one_worth_most` |
| the builders step priced at the knee | `test_a_builders_step_is_priced_at_the_count_it_names` |

Deviation: the instant-build price is the most a pinned element can give; no width model was added (Out of Scope).

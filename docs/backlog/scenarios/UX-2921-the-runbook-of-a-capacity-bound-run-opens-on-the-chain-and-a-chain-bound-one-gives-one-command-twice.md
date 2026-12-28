# UX-2921: the runbook of a capacity-bound run opens on the chain, and a chain-bound one gives one command twice

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the `bga view` design review, round 266, 2026-12-23 (`/mnt/project-files/view-ui-review/round-266/`) | **Serves:** R1, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_advice_follows_the_diagnosis.py`

## Motivation

Page N is capacity-bound and says builder slots set the wall, "not the chain". Its first runbook step, the one with the
highlighted button, is `bga blast m068.bst`, "the build cannot finish sooner than this chain"; m068 is in none of the
three actions above it. The sentence over them advises "CPU binds at 4 builders: run with 4 and measure it" on a run that had 4. The
first finding says "do NOT raise capacity" and offers `bga sweep`. On S the step names a 9.0 s element, 3.2% of the
chain, under a 36.9 min action. On F and L, chain-bound, steps 1 and 2 are the same `bga blast` command.

F, L, D: freedesktop-sdk captures 50603910266, 47211049173, 46757126385; S: `bga gen-synthetic --store --seed 1 --layers 40
--width 60 --workload binaries`; N: the 300-element project, 4 builders x 4 jobs on 4 cores. Page code: PR 470 at `8eaa1ca87`.

## Decomposition

surfaces: `compute_next_steps`' order and `_capacity_step`'s sentence in `bga/findings.py`, the wait finding's command
inputs: chain-bound, capacity-bound at the recommended builders, capacity-bound below them, scheduler-bound
journey: what do I run next
gap: the steps were ordered for a chain-bound run and kept that order

## Required Fix

The first step follows from the diagnosis and its first action. A command appears once, with both reasons. A run
already at the recommended setting is not told to run with it, and a step that says not to raise capacity offers no
sweep.

## Out of Scope

The commands themselves; "Design agent skills for bga" may change them.

## Acceptance Test

On the core-bound and chain-bound pages the runbook holds no duplicate argv, and on the core-bound one the first step
names the first action's subject; restoring the fixed order reddens it.

## Outcome (round 267, 2026-12-23)

`$N` is the round 266 review's 300-element run at 4 builders x 4 jobs on 4 cores, 330 s; before is `8eaa1ca87`, after is this commit.

```text
runbook on $N, before   bga blast m068.bst · bga sweep · bga snapshot · bga compare
               after    bga blast m089.bst (the first action) · bga correlate · bga snapshot · bga compare
runbook on F and L      steps 1 and 2 were one `bga blast` command twice; now one step with both reasons
sentence on $N          "CPU binds at 4 builders: run with 4 and measure it" -> "CPU binds at 4 builders, the count this run had"
wait finding on $N      "do NOT raise capacity" handed over `bga sweep`; now `bga correlate`
```

`python -m pytest -q tests/unit/test_the_advice_follows_the_diagnosis.py` prints `15 passed`; under each mutation:

| mutation | first red |
|---|---|
| the sentence without the equal-count branch | `test_a_run_at_its_supported_count_is_not_told_to_run_with_it` |
| the chain step back on a capacity-bound run | `test_the_runbook_opens_on_the_first_action` |
| the wait step always sweeps | `test_a_step_that_says_not_to_raise_capacity_offers_no_sweep` |
| steps are not merged | `test_a_command_is_offered_once_with_both_reasons` |

Deviation: a merged step keeps the later step's id and source, because that one names the finding. The golden run offers three steps, so
`test_exemption_from_execution_stays_a_minority` now bounds the exempt steps by count.

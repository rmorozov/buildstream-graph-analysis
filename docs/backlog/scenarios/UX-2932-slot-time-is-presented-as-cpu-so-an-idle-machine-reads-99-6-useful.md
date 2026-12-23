# UX-2932: slot time is presented as CPU, so an idle machine reads 99.6% useful

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the `bga view` design review, round 266, 2026-12-23 (`/mnt/project-files/view-ui-review/round-266/`) | **Serves:** R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_page_says_it_in_the_readers_words.py`

## Motivation

"What did the machine cost to run this?" on S reads "Effective CPUs 4", "Capacity CPU 3.1 h", "Useful 99.6%". Two
sections away the same page says 0.86 of 4 cores were busy. On N it is 98.6% beside 3.25 of 4. The gloss behind
"Useful" says slot-time; the labels say CPU. `UX-1245` corrected the oversubscription line of this section and `UX-1269`
one gloss.

F, L, D: freedesktop-sdk captures 50603910266, 47211049173, 46757126385; S: `bga gen-synthetic --store --seed 1 --layers 40
--width 60 --workload binaries`; N: the 300-element project, 4 builders x 4 jobs on 4 cores. Page code: PR 470 at `8eaa1ca87`.

## Decomposition

surfaces: the utilisation section's titles in `bga/schemas.py` and the page's labels
inputs: slots full and cores idle, both full, neither full, no Plane 2
journey: size the agent
gap: builders are counted in units of cores

## Required Fix

The section names builder slots as slots, and where Plane 2 measured cores it states that share beside them.

## Out of Scope

The figures and the published keys.

## Acceptance Test

On the slots-full, cores-idle page no visible label in the section calls slot time CPU, and the cores' share is there;
restoring a label reddens it.

## Outcome (round 268, 2026-12-23)

Before is `8eaa1ca87`, after is this commit; read in the browser and in `bga analyze`.

```text
titles   before  Effective CPUs · Capacity CPU · Useful share · Idle share · Wasted share
         after   Capacity, one slot a core · Slot time available · Slot time used · idle · wasted · Cores busy
S        after   slot time used 99.6%, cores busy 21.4%
```

The keys are unchanged; `cores_busy_share` is new, and only where Plane 2 measured it.

`python -m pytest -q tests/unit/test_the_page_says_it_in_the_readers_words.py` prints `14 passed`; under each mutation:

| mutation | first red |
|---|---|
| a CPU title on slot time | `test_slot_time_is_not_called_cpu_and_the_cores_stand_beside_it` |
| no share of cores | the same |

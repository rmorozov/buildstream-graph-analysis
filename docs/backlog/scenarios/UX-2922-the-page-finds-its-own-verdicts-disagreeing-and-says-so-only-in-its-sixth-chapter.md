# UX-2922: the page finds its own verdicts disagreeing and says so only in its sixth chapter

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the `bga view` design review, round 266, 2026-12-23 (`/mnt/project-files/view-ui-review/round-266/`) | **Serves:** R1, R4 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_page_says_it_in_the_readers_words.py`

## Motivation

On page N "What did not add up?" lists three disagreements, all about capacity, which is what the decision rests on.
The first screen says "high confidence · 100% task coverage" and does not mention them. The rows print payload keys:
"headline.diagnosis reads capacity_bound; capacity_verdict reads capacity matched demand, checks ran" (styleguide §4g).
One of the three is `UX-1268`'s pair: the capacity section still answers "Capacity matched demand".

F, L, D: freedesktop-sdk captures 50603910266, 47211049173, 46757126385; S: `bga gen-synthetic --store --seed 1 --layers 40
--width 60 --workload binaries`; N: the 300-element project, 4 builders x 4 jobs on 4 cores. Page code: PR 470 at `8eaa1ca87`.

## Decomposition

surfaces: `bga/consistency.py`'s detail text, the "What this run supports" line
inputs: no disagreement, one that involves the diagnosis, one that does not
journey: can I act on this
gap: the check runs and its result does not reach the reader it protects

## Required Fix

A disagreement that involves the diagnosis or the recommendation is named beside the confidence line with a link, and
its sentence uses the sections' reader names.

## Out of Scope

Which of the disagreeing verdicts is right.

## Acceptance Test

On the core-bound page the evidence line counts and links the disagreements and no visible text there holds a payload
key; dropping the count reddens it.

## Outcome (round 268, 2026-12-23)

Before is `8eaa1ca87`, after is this commit; read in the browser and in `bga analyze`.

```text
N, evidence line   before  "high confidence"    after  also "3 verdicts disagree with the diagnosis or its advice", a link
S                                               after  "1 verdict disagrees with the diagnosis or its advice"
F, L, D                                         after  no line; the check found none
N, one detail      before  "headline.diagnosis reads capacity_bound; capacity_verdict reads ..."
                   after   "The diagnosis: capacity-bound. Whether the capacity was right: capacity matched demand, checks ran."
```

A record gains `decides`; its pair and verdict keys stay in the JSON (`bga:undrawn`). The row's Type cell still prints the published
`verdict_disagreement`.

`python -m pytest -q tests/unit/test_the_page_says_it_in_the_readers_words.py` prints `14 passed`; under each mutation:

| mutation | first red |
|---|---|
| the count dropped | `test_the_evidence_line_counts_and_links_the_ones_that_decide` |
| a payload key in the detail | `test_a_disagreement_is_said_in_the_sections_names` |
| a lone record draws its keys | `test_and_neither_one_row_nor_two_draws_them[1]` |
| the table draws its keys | the same, [2] |

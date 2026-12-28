# UX-2930: an element's card repeats its lead and marks an absent measurement High

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the `bga view` design review, round 266, 2026-12-23 (`/mnt/project-files/view-ui-review/round-266/`) | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_page_says_it_in_the_readers_words.py`

## Motivation

The card of `cmake-stage1.bst` on F has four High notes. The first two open with the same words, "holds 56.2% of the
critical path and fixing it is worth 14.2 min (26.3% of the build)". The second goes on "contention not measured: 0 s
sampled with no other element building", which reports that nothing was found. A Medium note says "see the memory
envelope above", and the card has none. The card gives the peak as 1.9 GiB, 1909 MiB and 1909 MiB. A command is cut in
mid-word, "/components/_p".

F, L, D: freedesktop-sdk captures 50603910266, 47211049173, 46757126385; S: `bga gen-synthetic --store --seed 1 --layers 40
--width 60 --workload binaries`; N: the 300-element project, 4 builders x 4 jobs on 4 cores. Page code: PR 470 at `8eaa1ca87`.

## Decomposition

surfaces: the notes `bga/correlate.py` writes for an element, the card in `bga/viewer/element.js`
inputs: an element on the chain with contention measured and not, one off the chain
journey: look inside the first element
gap: sentences written for the text report's order are read alone on a card

## Required Fix

The element's worth is said once, by the card. An absent measurement is Info. A note points only at what the card
holds, and one quantity has one unit.

## Out of Scope

The text report's own order.

## Acceptance Test

On a page with contention unmeasured no High note says "not measured" and no two notes share their first clause;
restoring the shared prefix reddens it.

## Outcome (round 268, 2026-12-23)

Before is `8eaa1ca87`, after is this commit; read in the browser and in `bga analyze`.

`cmake-stage1.bst` on F:

```text
before  High "holds 56.2% of the critical path and fixing it is worth 14.2 min (26.3% of the build) — ..." twice
        High "... contention not measured"; Medium "see the memory envelope above"; 1.9 GiB and 1909 MiB
after   High "3.5 min of its 29.8 min sampled with a core free (11.9%) ran at or under 1.25 cores busy ..."
        Info "Contention not measured: ..."; Medium "Its largest single process peaked at 1.9 GiB resident"
```

`text` is as published before; `note` is there where a card says less, and the card reads it.

`python -m pytest -q tests/unit/test_the_page_says_it_in_the_readers_words.py` prints `14 passed`; under each mutation:

| mutation | first red |
|---|---|
| the worth in front of each note | `test_a_cards_notes_do_not_repeat_its_worth` |
| an absent measurement High | `test_an_absent_measurement_is_info` |

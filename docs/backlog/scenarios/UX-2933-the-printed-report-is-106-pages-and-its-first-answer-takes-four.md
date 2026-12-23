# UX-2933: the printed report is 106 pages and its first answer takes four

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the `bga view` design review, round 266, 2026-12-23 (`/mnt/project-files/view-ui-review/round-266/`) | **Serves:** R4 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_page_says_it_in_the_readers_words.py`

## Motivation

F printed to A4 at rest is 106 pages, 55 of them the elements chapter. The decision covers pages 1 to 4: every
`details` opens in print and `details { break-inside: avoid; }` pushes each "Why" to a page of its own, which leaves
page 1 two thirds empty. "What should I run next?" starts on page 5.

F, L, D: freedesktop-sdk captures 50603910266, 47211049173, 46757126385; S: `bga gen-synthetic --store --seed 1 --layers 40
--width 60 --workload binaries`; N: the 300-element project, 4 builders x 4 jobs on 4 cores. Page code: PR 470 at `8eaa1ca87`.

## Decomposition

surfaces: the print block of `bga/viewer/style.css`
inputs: 126 and 2,402 elements; folds open and closed on screen
journey: print the report for a meeting
gap: print opens everything (`UX-1154`, `UX-1161`) with no bound on the result

## Required Fix

The decision and its runbook fit two pages, and the elements chapter prints at its opening bound with a count of what
is left out.

## Out of Scope

The export file.

## Acceptance Test

Printed to A4 on the two-plane page, the runbook's heading is on page 2 or earlier and the page count is under a
declared bound; restoring the break rule reddens it.

## Outcome (round 268, 2026-12-23)

Before is `8eaa1ca87`, after is this commit; read in the browser and in `bga analyze`.

```text
A4 pages                 before   after
F                        106      72
F, the runbook starts    page 5   page 2
S / D                    -        61 / 75
guard page, 114 elements 70 and 75 with either half undone, 67 with both
```

The rest is every other fold, which `UX-1154` opens on paper by decision. The bound is 68 on the guard's page.

`python -m pytest -q tests/unit/test_the_page_says_it_in_the_readers_words.py` prints `14 passed`; under each mutation:

| mutation | first red |
|---|---|
| folds kept whole again | `test_the_decision_and_its_runbook_fit_two_pages_and_the_print_is_bounded` |
| pairs stacked | the same |
| every card printed | the same |
| the paper's note on screen | the same |

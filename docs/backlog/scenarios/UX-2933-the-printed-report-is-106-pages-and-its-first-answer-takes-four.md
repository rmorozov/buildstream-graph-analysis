# UX-2933: the printed report is 106 pages and its first answer takes four

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the `bga view` design review, round 266, 2026-12-23 (`/mnt/project-files/view-ui-review/round-266/`) | **Serves:** R4 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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

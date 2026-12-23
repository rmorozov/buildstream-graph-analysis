# UX-2931: on a capacity-bound run the what-if offers the chain's elements

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the `bga view` design review, round 266, 2026-12-23 (`/mnt/project-files/view-ui-review/round-266/`) | **Serves:** R1, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

On S "Choose the fixes" offers five elements, and none is among the three the page ranks. Ticking the first takes the
build to 47.0 of 47.2 min. On N it offers m089 and not m051 or m177, ranks 2 and 3. The answer is a new total and does
not say what it saves. `UX-2841` (PR 470) prices the selection at the run's builders; the list still comes from the
critical path.

F, L, D: freedesktop-sdk captures 50603910266, 47211049173, 46757126385; S: `bga gen-synthetic --store --seed 1 --layers 40
--width 60 --workload binaries`; N: the 300-element project, 4 builders x 4 jobs on 4 cores. Page code: PR 470 at `8eaa1ca87`.

## Decomposition

surfaces: the candidate list in the page's what-if, its answer sentence
inputs: chain-bound, capacity-bound, a selection worth nothing
journey: what if I fix these; continues `UX-2841`
gap: the price moved with the diagnosis and the list did not

## Required Fix

The list starts with the ranked actions for this diagnosis, and the answer says the saving beside the total.

## Out of Scope

Free entry of any element.

## Acceptance Test

On the core-bound page every ranked element is in the list and the answer holds the saving; taking the list from the
chain reddens it.

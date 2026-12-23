# UX-2934: the headline table calls the first action "none" and drops every saving

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the `bga view` design review, round 266, 2026-12-23 (`/mnt/project-files/view-ui-review/round-266/`) | **Serves:** R1 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

On S and N "What should I fix first, and what is it worth?" lists its first row as Element "none", reasoning in
"Capacity recommendation", and has no Worth column. The hero above it gives 36.9 min, 5.1 s and 3.8 s for the same rows.
Above the table "Chain 9.8%", "Chain bound 90.0%" and "Chain share of Time tasks were running" are one ratio, its limit
and its base, on three rows.

F, L, D: freedesktop-sdk captures 50603910266, 47211049173, 46757126385; S: `bga gen-synthetic --store --seed 1 --layers 40
--width 60 --workload binaries`; N: the 300-element project, 4 builders x 4 jobs on 4 cores. Page code: PR 470 at `8eaa1ca87`.

## Decomposition

surfaces: the headline section's action table and pairs in `bga/viewer/`
inputs: actions with an element, with a step, with a saving, with a replayed saving
journey: what is it worth
gap: `replayed_delta_us` and `step` have no column

## Required Fix

A row shows its step where it has no element and its saving under one Worth column. The chain ratio is one line.

## Out of Scope

The hero.

## Acceptance Test

On the capacity-bound page no cell in the table reads "none" and each row with a price shows it; dropping the step
column reddens it.

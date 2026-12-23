# UX-2924: the chain folds by position and hides its second-longest element

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the `bga view` design review, round 266, 2026-12-23 (`/mnt/project-files/view-ui-review/round-266/`) | **Serves:** R1 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

On F the chain has 13 elements. The drawing and the table show the first six and last three. Four of those are cached
and read "0.0 s". The four behind "+4 More" include `components/python3.bst`, 10.0 min, 18.5% of the path and the
second-longest. The section asks "Which elements are on the chain that binds?".

F, L, D: freedesktop-sdk captures 50603910266, 47211049173, 46757126385; S: `bga gen-synthetic --store --seed 1 --layers 40
--width 60 --workload binaries`; N: the 300-element project, 4 builders x 4 jobs on 4 cores. Page code: PR 470 at `8eaa1ca87`.

## Decomposition

surfaces: the chain drawing and `critical_path_detail`'s fold in `bga/viewer/`
inputs: a chain with cached elements at its head, one with none, one short enough not to fold
journey: which element do I shorten
gap: `UX-1210` fixed the fold's count, and the fold still picks by position

## Required Fix

The fold keeps the longest elements, in chain order. Cached elements collapse first, as one box with their count.

## Out of Scope

The chain's own order.

## Acceptance Test

On a planted chain with four zero-length heads and a long middle element the middle one is drawn at rest and the
heads are one box; folding by position reddens it.

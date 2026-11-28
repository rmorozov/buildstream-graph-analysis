# UX-1403: one run's report does not contradict itself

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R1, R8 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

Three readings, bga 0.6.3: on `dd4b4ece-incremental-b4j4-41294887387` Key Findings calls openssl "worth nothing to fix today" and
also "step 2, 25.8 min, pays off after the step before"; on `783dba2b-cold-b4j4-45353008659` it says "Start with gcc-base" while
Next says "bootstrap/gcc.bst is the first thing to fix"; `compare` of two runs both printed "1.00 (high)" says "at least one run's
confidence is below the 'high' band".

## Decomposition

Surfaces: `bga/findings.py` (off-path and joint-saving findings), `bga/cli.py` Next, `bga/compare.py` caveat. Three classes, one each.

## Required Fix

An element the joint order names is not listed as worth nothing; Next's first fix is the joint order's first; the caveat reads the
same band the printed confidence does.

## Out of Scope

Wording beyond the three lines.

## Acceptance Test

The three readings above no longer disagree; one synthetic guard per class, each reddened by its mutation.

## Outcome

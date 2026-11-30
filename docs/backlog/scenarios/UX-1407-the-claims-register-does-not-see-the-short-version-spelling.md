# UX-1407: the claims register's completeness pattern does not see the short version spelling

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-990 | **Found by:** the 2.8.1 → 2.8.2 bump, 2026-11-30 — two lines in `tools/` name a version the register never asked about | **Serves:** the next bump, and the round that trusts the register's per-line completeness | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_behaviour_claim_names_the_bst_it_was_read_on.py`

## Motivation

`UX-990` made the register's completeness per versioned *line*: every
line in `bga/` or `tools/` that names a BuildStream version is a
registered claim or a declared `provenance` entry. The pattern is
`\bBuildStream \d+\.\d+\.\d+\b`, so the short spelling escapes it:

```text
$ git grep -nIE '\bbst [0-9]+\.[0-9]+\.[0-9]+' -- bga tools
tools/bst_cache_logs.py:16:Measured against real bst 2.7.0 logs rather than designed against the
tools/bst_show_to_graph.py:86:# 42.28s/5,001 (`genproj.py`, bst 2.8.1, this container) - 300s is 7x
```

Both are provenance - when a reading or a measurement was taken - so
nothing is wrong in the tree today. What is wrong is the claim the
guard makes about itself: completeness is asserted over one spelling
of the same fact, and a behaviour claim written in the short form
would age unseen.

## Decomposition

Input classes: the long spelling, registered; the long spelling,
unregistered; the short spelling, provenance; the short spelling, a
behaviour claim.

## Required Fix

`VERSIONED` sees both spellings; the two lines above are declared
`provenance` with their reasons.

## Out of Scope

Rewording either line - the spelling is not the defect.

## Acceptance Test

With the widened pattern the register is complete and green; adding a
line that names `bst <version>` in `bga/` or `tools/` and registering
nothing for it reds the completeness clause.

## Outcome

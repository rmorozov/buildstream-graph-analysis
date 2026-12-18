# UX-1407: the claims register's completeness pattern does not see the short version spelling

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** UX-990 | **Found by:** the 2.8.1 → 2.8.2 bump, 2026-11-30 — two lines in `tools/` name a version the register never asked about | **Serves:** the next bump, and the round that trusts the register's per-line completeness | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_behaviour_claim_names_the_bst_it_was_read_on.py::test_the_pattern_sees_both_spellings`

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

## Outcome (round 199, 2026-12-05) — 🟢 Done

**Premise:** held — two `bst <version>` lines in `tools/`, both unseen by the register.

### The gap, measured

```text
$ git grep -nIE '\bbst [0-9]+\.[0-9]+\.[0-9]+' -- bga tools       # main 3ca511e7
tools/bst_cache_logs.py:16:Measured against real bst 2.7.0 logs rather than designed against the
tools/bst_show_to_graph.py:86:# 42.28s/5,001 (`genproj.py`, bst 2.8.1, this container) - 300s is 7x
$ echo '# behaves this way on bst 2.8.2' >> tools/bst_show_to_graph.py; pytest -q <the guard>
6 passed
```

### After

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_a_behaviour_claim_names_the_bst_it_was_read_on.py
7 passed
$ echo '# behaves this way on bst 2.8.2' >> tools/bst_show_to_graph.py; pytest -q <the guard>
E   AssertionError: register or mark provenance in bst_claims.json: ['tools/bst_show_to_graph.py:426']
1 failed, 6 passed
```

`VERSIONED` reads `(?:\bBuildStream|`bst`|\bbst) \d+\.\d+\.\d+\b`; the two lines are `provenance` with reasons.
The round 199 breaker found a third short spelling, `` `bst` 2.7.0 `` at `tools/bst_show_to_graph.py:10`,
now read and declared too, and two `BuildStream 2.8` behaviour claims no three-part pattern sees: `UX-1760`.

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| A1 | an unregistered `bst 2.8.2` line in `tools/` | completeness, 1 of 7 |
| A2 | `VERSIONED` back to the long spelling | `test_the_pattern_sees_both_spellings`, 1 of 7 |
| A3 | the two new provenance entries removed | completeness, 1 of 7 |
| C1 | the backticked `` `bst` `` spelling dropped | `test_the_pattern_sees_both_spellings`, 1 of 7 |

### Deviation from the Required Fix

None.


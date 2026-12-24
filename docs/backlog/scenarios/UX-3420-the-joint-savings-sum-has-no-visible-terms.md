# UX-3420: The joint saving's `alone` sum has no visible terms

**Priority:** Low | **Status:** 🔴 Not Started | **Found by:** the repeat outsider walk, 2026-12-24, main 5baf534a9, examples/06 renamed (/mnt/project-files/agent-skills-walk-2026-12-24-repeat/) | **Serves:** R1 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_joint_savings_sum_shows_its_terms.py`

## Motivation

The page lists `engine 9.0 s, net 3.0 s, audio 3.0 s, input 3.0 s`, then `16.0 s ... is what the top 3 are worth together. That is more than the 12.0 s
alone`. The three are engine, schema and net: 9.0 + 0 + 3.0. The rows above add up to 15 s, so the reader checks the sum and fails.

## Decomposition

surfaces: the `joint-saving` finding in `bga/findings.py`
inputs: the joint elements equal to the table's top, and not; relations add, overlap and compound
journey: R1 reads the ranking
gap: a sum with no terms beside it

## Required Fix

Where the sum is printed, its terms are too.

## Decision

Files: bga/findings.py, tests/unit/test_a_joint_savings_sum_shows_its_terms.py
Guard: `tests/unit/test_a_joint_savings_sum_shows_its_terms.py`
Mutation: the terms dropped
Model: sonnet, high

- **Route:** `more than the 12.0 s alone (engine.bst 9.0 s, schema.bst 0 ms, net.bst 3.0 s)`, from the savings that made `sum_of_individual_us`; the title says `these 3` where the elements are not the table's first ones.

## Out of Scope

The horizon's order.

## Acceptance Test

On the walk's first run the terms printed add up to the sum printed.

## Outcome

Fixture: the walk's run `20261224T092707Z`, `bga analyze <run> --plane2 <plane2.json>`.

**The gap measured** (before):

```text
16.0 s (44.9% of the build) is what the top 3 are worth together
That is more than the 12.0 s alone: a later step pays off only once the earlier ones are done
```

**The close measured** (after; 9.0 + 0 + 3.0 = 12.0):

```text
16.0 s (44.9% of the build) is what these 3 are worth together
That is more than the 12.0 s alone (9.0 s + 0 ms + 3.0 s, in the order below): a later step pays off only once
the earlier ones are done
In this order: engine.bst (...) -> schema.bst (...) -> net.bst (...)
```

`bga whatif <run> --element engine.bst --element schema.bst --element net.bst` says the same pair: 12.000s alone,
16.000s together.

The terms are computed in `bga/analyzer.py` beside `sum_of_individual_us`, from the same durations, and held on
the result: no JSON key is added. `tests/fixtures/with_timeline/analyze.json` regenerated (title and detail).

`--rate`'s priced row says `these 3 together` where a row above is not one of them, or where the card says these.

**Mutations** (guard: 8 tests):

| mutation | red |
|---|---|
| terms dropped in the finding | 2 failed, 2 passed |
| terms from the longest task, not the sum's durations | 1 failed, 3 passed |
| the title always `the top` | 1 failed, 3 passed |
| the terms named again | 1 failed, 3 passed |
| no further decimal where the rounded terms miss the sum | 1 failed, 4 passed |
| the priced row's rows not read | 1 failed, 7 passed |
| the priced row's card not read | 1 failed, 7 passed |

**Against the Decision's example:** the terms carry no element names. A card names an element once (`UX-1266`,
`test_findings_say_each_thing_once.py`, which the named form reddened), and the order line under the sum names the
same three in the same order. Where the rounded terms miss the rounded sum, sum and terms take more decimals:
`2.08 s (1.04 s + 1.04 s)`. 600 random runs, 423 cards with a sum: 129 missed it before, 0 now.

**Surfaces past the Decision's:** `bga/analyzer.py` (the finding has no graph to price one element alone).

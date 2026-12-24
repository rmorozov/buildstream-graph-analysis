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

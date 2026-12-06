# UX-1905: a lane patches breaker Highs without a bound, and the fourth patch is no likelier to converge than the first

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the workflow review of 2026-12-06 (Ruslan's thread "Assess jobserver readiness for a real project"; doc https://claude.ai/artifact/Q4aB6HKicQHbaT9PZuoCmu) | **Serves:** every systems lane from the pilot lanes on | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_systems_lane_is_designed_before_it_is_built.py`

## Motivation

The hook latch of #380 took passes a-e and #392's parser and classifier 4 + 3, each pass finding a new High at
the newest edge, before an architect review replaced the mechanism. Make's command-line grammar across
three make versions has no end; a parser closes one spelling per pass.

## Required Fix

1. The breaker's report tags each failure `new` (code the lane wrote) or `pre-existing` and opens with
   `new Highs: N`.
2. The architect's brief: after two passes with a new High in the lane's code, the lane comes back to the
   architect, whose answer is a different mechanism when the surface is unbounded.

## Out of Scope

A tool that counts passes: breaker reports live in scratch, so counting is the session's judgement.

## Acceptance Test

`python3 -m pytest -q -p no:xdist tests/unit/test_a_systems_lane_is_designed_before_it_is_built.py tests/unit/test_an_agent_rule_has_a_card_row.py`
in this checkout: green, and each mutation in the Outcome reddens it.

## Outcome

Gap: passes per lane from round docs 197, 203 and 206 and the steward's handoff log, 2026-12-06.

Close:

The briefs as committed; the rule's card row says counting is judgement.

| mutation | reddened | count |
|---|---|---|
| architect.md "After two breaker passes" -> "three" | `test_the_architect_designs_the_lane_and_is_its_fork` | 1 failed |
| breaker.md "Open with `new Highs: N`" dropped | `test_the_breaker_attacks_the_design_and_counts_new_highs` | 1 failed |
| reverted | — | 27 passed |

Deviation: none.

# UX-1907: a review fix answers its finding, not the invariant behind it, and books its cost somewhere else

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the workflow review of 2026-12-06 (Ruslan's thread "Assess jobserver readiness for a real project"; doc https://claude.ai/artifact/Q4aB6HKicQHbaT9PZuoCmu) | **Serves:** every systems lane from the pilot lanes on | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_systems_lane_is_designed_before_it_is_built.py`

## Motivation

Round 202's three Codex and steward fixes to the pool's drain each answered their finding and made an
honest give-back book as surplus elsewhere (UX-1831, UX-1838).

## Required Fix

A fix in systems code names, in its commit body, the invariant it restores (`Restores:`) and its cost elsewhere; the breaker reads it against that invariant. Stated in `codex-reviews.md` and `breaker.md`.

## Out of Scope

A commit-message hook enforcing `Restores:`.

## Acceptance Test

`python3 -m pytest -q -p no:xdist tests/unit/test_a_systems_lane_is_designed_before_it_is_built.py tests/unit/test_an_agent_rule_has_a_card_row.py`
in this checkout: green, and each mutation in the Outcome reddens it.

## Outcome

Gap: round 202's document and UX-1831/1838's Found by lines.

Close:

The procedure and brief as committed.

| mutation | reddened | count |
|---|---|---|
| codex-reviews.md `Restores:` -> `Fixes:` | `test_a_review_fix_names_what_it_restores` | 1 failed |
| reverted | — | 27 passed |

Deviation: unguarded beyond the text: a commit body is not read by any test.

# UX-2692: a line in conftest makes push-check the whole suite

**Priority:** High | **Status:** 🟡 In Progress | **Depends on:** — | **Found by:** Ruslan's thread "Speed up our quality gate", 2026-12-22 | **Serves:** every session that pushes, and the steward's combined branches | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_push_waits_a_bounded_time_for_its_selection.py`

## Motivation

`push-check` took the steward 25 to 40 min on 2026-12-22. `dev_touching.select` over the last 14 merges to main, priced
from `tests/ci_reference.json` on four cores: six selected every file (30.7 min), because the diff held `conftest.py`,
`tiers.py`, `pyproject.toml` or the `Makefile`; three more cost 9.9 to 12.9 min. A new skip reason is a line of `conftest.py`.
The pull request runs every file anyway, so the wide selection is the same reading taken twice.

## Decomposition

surfaces: `tools/dev_push_tests.py` (new), `Makefile`
inputs: a harness-only diff; a diff whose own tests exceed the budget; an unmeasured file
gap: a selector with no bound is the suite on the days it is wide
track: judgement

## Required Fix

`push-check` selects inside a budget of CI file-seconds: the diff's own tests and the census always, the rest cheapest
first, and it prints what it left. `make test-touching` without a budget is unchanged.

## Out of Scope

The commit hook, which already declines the wide selection; the merge gate, which still runs every file.

## Acceptance Test

The 14 merges re-priced with the budget: none over 5 min, but where the diff's own test files and the census alone cost more (#436, 7.0 min). What is left out is named with its cost.

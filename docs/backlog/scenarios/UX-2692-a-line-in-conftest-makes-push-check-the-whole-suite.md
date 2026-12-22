# UX-2692: a line in conftest makes push-check the whole suite

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan's thread "Speed up our quality gate", 2026-12-22 | **Serves:** every session that pushes, and the steward's combined branches | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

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

The 14 merges re-priced with the budget: none over 5 min, but where the diff's own test files and the census alone cost
more. What is left out is named with its cost.

## Outcome (round 252, 2026-12-22) — 🟢 Done

**Premise:** held.

### The gap, measured

Six of the last 14 merges to main selected the whole suite (30.7 min on CI's clock over four cores), three more cost 9.9
to 12.9 min.

### After

The 14 re-priced through `within(changed, 600)`, at 0.465 s of wall per CI file-second, this container's own rate:

```text
12 of 14   1.8 to 4.7 min
#436      12.1 min   its own changed tests and the census are 1,556 s
#429       6.4 min   the same, 823 s
```

This branch, whose diff holds `conftest.py` and the `Makefile`: `522 test file(s), 600s of CI's time; left to the pull
request's suite: 643 file(s), 6572s`, `9423 passed, 121 skipped in 315.15s`, `make push-check` 7 min 27 s.

### Mutations verified red and reverted (5)

| # | mutation | reddened |
|---|---|---|
| B1 | no budget | 4 clauses |
| B2 | the census waits its turn | 3 |
| B3 | a harness path selects the suite | 2 |
| B4 | `push-check` passes no budget | 1 |
| A9 | a harness diff fills nothing | 1 |

### Deviation from the Required Fix

The budget began at 1,200, priced as five minutes on CI's clock; the same selection took 9 min 18 s here, so it is 600. The
advisor's reading added the fill: a `conftest.py` diff ran 52 files, and now runs 811.

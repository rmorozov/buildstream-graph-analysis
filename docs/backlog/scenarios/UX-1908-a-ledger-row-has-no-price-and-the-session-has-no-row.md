# UX-1908: a ledger row has no price and a lane's own session has no row, so a workflow review compares tokens instead of dollars

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the workflow review of 2026-12-06 (Ruslan's thread "Assess jobserver readiness for a real project"; doc https://claude.ai/artifact/Q4aB6HKicQHbaT9PZuoCmu) | **Serves:** every systems lane from the pilot lanes on | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_run_row_carries_its_model_and_cost.py`

## Motivation

Of 322 `agent-runs.md` rows for rounds 179-206 about one in ten carries a cost; round 197 (#380, eight
breaker passes) has one breaker row and round 206 records no model at all. The lane and steward sessions,
opus with a 1M context running for days, are in no row, though `dev_track_cost.py --ledger` prices a
session transcript ($7.80 for this thread's 37 minutes).

## Required Fix

1. `dev_track_cost.py --ledger <transcript> --agent session` writes a lane session's own row.
2. From round 208 every row carries a versioned model and a `$` cost, and every round has a `session`
   row: `tests/unit/test_a_run_row_carries_its_model_and_cost.py`.
3. The closer's brief and CLAUDE.md say so.

## Out of Scope

Re-pricing rounds 179-207.

## Acceptance Test

`python3 -m pytest -q -p no:xdist tests/unit/test_a_run_row_carries_its_model_and_cost.py`
in this checkout: green, and each mutation in the Outcome reddens it.

## Outcome

Gap: the ledger census in the workflow review, 2026-12-06.

Close:

```text
$ python3 tools/dev_track_cost.py --ledger ~/.claude/projects/-home-user/<this thread>.jsonl --round 207 --task session
| 207 | None | opus-5-5 | session | 290k | 110 | 37.4 m | $7.80 |  |  |      (before --agent)
```

| mutation | reddened | count |
|---|---|---|
| `FIRST = 208` -> `300` | `test_an_unpriced_or_unversioned_row_is_named`, `test_a_round_with_no_session_row_is_named` | 2 failed |
| the session-row check -> `if False` | `test_a_round_with_no_session_row_is_named` | 1 failed |
| the `--agent` rewrite -> `if False` | `test_the_cost_tool_names_a_session_row` | 1 failed |
| Codex r4818722822: the cell insert back | `test_the_session_cell_replaces_an_attributed_agent` | 1 failed |
| reverted | — | 29 passed |

Deviation: round 207, this one, is left unpriced: its session transcript is still growing when the row would be written.

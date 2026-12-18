# UX-1906: the implementer's model follows the code's area and size, not how clear its design is

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the workflow review of 2026-12-06 (Ruslan's thread "Assess jobserver readiness for a real project"; doc https://claude.ai/artifact/Q4aB6HKicQHbaT9PZuoCmu) | **Serves:** every systems lane from the pilot lanes on | **Topic:** guards | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_systems_lane_is_designed_before_it_is_built.py`

## Motivation

Since round 179 implementer runs went 63 opus, 25 sonnet, 1 haiku, opus holding 20.3M of 23.5M recorded
fresh tokens. The one controlled reading, round 173, gave the same four rows to sonnet medium ($2.76),
opus low ($7.79) and haiku ($2.60): every arm was held, for defects in the shared Decision.

## Required Fix

`tools/dev_track_model.py TASK...` reads the Decision: none -> the session's own; `Size:` 20 or fewer ->
haiku medium; Files writing the hook, the spine, the token client, `shutdown.py` or `lifecycle.py` ->
opus medium; otherwise sonnet high. Never opus low. `implementer.md` defaults to sonnet at high, and the
architect's template gains `Size:`.

## Out of Scope

A paired reading of sonnet high against opus medium: Ruslan declined it this week for the token budget (2026-12-06).

## Acceptance Test

`python3 -m pytest -q -p no:xdist tests/unit/test_a_systems_lane_is_designed_before_it_is_built.py tests/unit/test_an_agent_rule_has_a_card_row.py`
in this checkout: green, and each mutation in the Outcome reddens it.

## Outcome

Gap: `docs/audits/agent-runs.md` rows 179-206 by agent and model; round 173's arm totals.

Close:

```text
$ python3 tools/dev_track_model.py docs/backlog/scenarios/UX-1860-*.md
session -  docs/backlog/scenarios/UX-1860-...  no Decision: the judgement is the session's own
```

| mutation | reddened | count |
|---|---|---|
| implementer.md `effort: high` -> `medium` | `test_the_implementer_brief_defaults_to_sonnet_at_high` | 1 failed |
| `hook.c` dropped from `CONCURRENT` | `test_the_decision_picks_the_model` | 1 failed |
| `HAIKU_LINES = 20` -> `0` | `test_the_decision_picks_the_model` | 1 failed |
| reverted | — | 27 passed |

Deviation: the >150-line route to opus is dropped; size still sends a small row to haiku.

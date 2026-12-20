# UX-2415: the costliest lane has no price, and a session is priced before it ends

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the workflow review of 2026-12-19 and its advisor pass (Ruslan's thread "Review agentic workflow cost and speed"; doc https://claude.ai/artifact/4Tzjvg2kazhEvMBWofGuou) | **Serves:** the next workflow review, and any decision on models or lane size | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; `test_a_run_row_carries_its_model_and_cost.py` accepts `no transcript in the container`

## Motivation

`docs/audits/agent-runs.md`, rounds 207 on: 241 rows, 213 priced, $911. Round 226 (#427, 18,026 added lines, seven code
breaker passes) is 28 rows with no cost, each noting `no transcript in the container`. Of 25 `session` rows, five say
`an estimate` and three were priced before the close; round 219's row prices a transcript that spans rounds. Sessions
are 28.6% of the priced total on those numbers, and three ran 18, 34 and 53 hours of wall, mostly waiting.

## Decomposition

surfaces: `tools/dev_track_cost.py --ledger --agent session`, the closer's brief, the steward's procedure, a session-end step that keeps the transcript
guards: a round closed in a container that no longer holds its transcripts; a session row written before the close commit
gap: the price is read from a transcript that dies with the container, at a moment the session is still spending
track: judgement

## Required Fix

1. Each run's usage is kept beside the round as it ends (the Agent tool's own figures are enough), so a row can be
   priced from another container.
2. A lane session ends at ready: the steward owns the wait for CI, Codex and the merge, and the session row is priced then.
3. Round 226 is priced from whatever survives, or its rows say what cannot be recovered.

## Out of Scope

Which model a role runs on; paired readings.

## Acceptance Test

A round's rows are re-priced in a fresh container to the cent; a `session` row dated before its round's close commit
reds; the estimate rows from round 220 on are replaced or named unrecoverable.

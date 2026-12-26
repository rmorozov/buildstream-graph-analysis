# UX-3186: `recc-compiled-elsewhere` has no words for two of the reasons a recc block can carry

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** architecture review 64, 2026-12-24 | **Serves:** R2, R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3776; the guard is that row's

## Motivation

`tools/native_trace/recc_cost.py` writes `metrics_reason` `missing` and `not-collected`; `bga/findings.py`'s `_RECC_NO_METRICS`
has neither, so the finding says "recc metrics unavailable" and not what to do:

```text
$ python3 -c "from bga import findings as f; print(sorted(f._RECC_NO_METRICS))"
['off', 'partial', 'stderr', 'udp', 'unattributed']
```

## Decomposition

surfaces: `bga/findings.py` `_RECC_NO_METRICS`
inputs: `missing` (the capture redirected the file, none arrived), `not-collected` (it did not redirect, or no sandbox row says)
journey: a reader of the recc finding who has no metrics learns how to get them
gap: two of the seven reasons have no text
track: judgement

## Required Fix

A text with a next step for each of the two.

## Out of Scope

New reasons.

## Acceptance Test

A guard reads every reason `recc_cost.py` can write and finds a text for it; it reddens when a key is dropped.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3776`](UX-3776-a-command-does-not-say-what-the-run-beside-it-holds-or-answers-a-mistake-with-silence.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

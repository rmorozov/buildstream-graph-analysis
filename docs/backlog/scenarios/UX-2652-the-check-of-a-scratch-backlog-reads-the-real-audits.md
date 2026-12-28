# UX-2652: `dev_close_task.py --check --scenarios <scratch>` reads this repository's round documents

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's merge of #448 and #450, 2026-12-22 | **Serves:** a session closing a round | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_two_rounds_close_without_a_shared_line.py`

## Motivation

Rounds 245 and 246 log one breaker Low under the same path and class. `UX-2414`'s check read `docs/audits` whatever
`--scenarios` named, so a scratch backlog of eight fixture rows was red for this repository's finding, and
`test_two_lanes_merge_in_either_order` stayed red after `UX-2650` filed it.

## Decomposition

surfaces: the breaker-Low entry of `CHECKS` in `tools/dev_close_task.py`
inputs: a scratch tree with its own `docs/audits`, a bare copy of the scenarios directory, this repository
gap: one of eleven properties took half its input from outside the tree it was pointed at

## Required Fix

The check reads the `audits` beside the scenarios directory it was given, and this repository's for a bare copy.

## Out of Scope

The other checks' roots.

## Acceptance Test

A Low seen twice in a scratch tree is reported and this repository's are not; restoring the fixed path reddens it.

## Outcome (steward's merge, 2026-12-22)

**Premise:** held.

### Before and after

```text
$ python3 -m pytest -q -p no:cacheprovider tests/unit/test_two_rounds_close_without_a_shared_line.py
before: 2 failed, 15 passed     after: 17 passed
```

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| M1 | `_audits_beside` returns this repository's directory always | 2 of 17 |

### Deviation from the Required Fix

None.

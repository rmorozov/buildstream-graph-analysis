# UX-1751: `architecture.md`'s newest Verification Log entry does not cover `UX-1573`'s `source_subtree.py` row

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 200's catch-up onto main `bc0a6583`, 2026-12-05 | **Serves:** a reader trusting the log's newest entry | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_verification_log_is_true.py`

## Motivation

`UX-1573` (`400ea2c7b`, #384) named `tools/native_trace/source_subtree.py` in the `bga capture` row with no log entry.
Main's newest entry credits `UX-1403`, whose commit a squash merge removed, so the staleness clause skips there;
on the round-200 branch the newest entry credits `UX-1442` (`a7af4d0`), and the merge brings `400ea2c7b` in after it.

```text
$ python3 -m pytest -q -p no:cacheprovider tests/unit/test_the_verification_log_is_true.py   # 0253c6aed
E   ... credits UX-1442 (a7af4d0); 1 substantive commit(s) have changed architecture.md since:
E     400ea2c7b UX-1573: the map and the architecture name source_subtree.py
1 failed, 30 passed
```

## Decomposition

surfaces: `docs/design/architecture.md` (the newest Verification Log entry)
guards: `tests/unit/test_the_verification_log_is_true.py`
gap: none - the guard reads it on any history that keeps the anchor
track: mechanical

## Required Fix

The newest entry is rewritten to cover the `source_subtree.py` row too, credited to this row, with the figures
re-read.

## Out of Scope

The skip on a squashed main (the anchor commit is absent there): a property of squash merges, not of this entry.

## Acceptance Test

`test_the_verification_log_is_true.py` passes on the merged branch, and reverting the entry reddens it.

## Outcome (round 200, 2026-12-05) — 🟢 Done

**Premise:** held.

### The gap, measured

The Motivation's run, on the catch-up merge `0253c6aed`: the newest entry credits `UX-1442` and `400ea2c7b` is
not its descendant.

### After

```text
$ python3 -m pytest -q -p no:cacheprovider tests/unit/test_the_verification_log_is_true.py
31 passed
```

The entry credits `UX-1751`, names the `source_subtree.py` row (`UX-1573`) beside the tail chapter (`UX-1442`), and
re-reads the figures: `bga analyze --schema` 66 top-level properties, `bga.contracts.ids()` 29.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| M1 | the entry credits `UX-1442` again | 1 of 31 |

### Deviation from the Required Fix

None.

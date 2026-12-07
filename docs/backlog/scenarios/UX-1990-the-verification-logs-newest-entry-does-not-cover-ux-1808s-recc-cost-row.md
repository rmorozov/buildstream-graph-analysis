# UX-1990: `architecture.md`'s newest Verification Log entry does not cover `UX-1808`'s `recc_cost.py` row

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's catch-up of #400 onto main `a31df3c2`, 2026-12-07 | **Serves:** a reader trusting the log's newest entry | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_verification_log_is_true.py`

## Motivation

Main's newest entry credits `UX-1936` (`f99188b`); #400 wrote its own `UX-1808` entry on a branch where
`UX-1936` did not exist, so on the catch-up neither entry is a descendant of the other's change.

```text
$ python3 -m pytest -q -p no:cacheprovider tests/unit/test_the_verification_log_is_true.py   # a150c36b
E   ... credits UX-1936 (f99188b); 2 substantive commit(s) have changed architecture.md since:
E     dc0ad19d8 Merge origin/main a31df3c2 into steward-400 (catch-up after round 209)
E     1f48430d7 UX-1808: recc's tree and statsd file are read per element
1 failed, 30 passed
```

## Decomposition

surfaces: `docs/design/architecture.md` (the newest Verification Log entry)
guards: `tests/unit/test_the_verification_log_is_true.py`
gap: none - the guard reads it on any history that keeps the anchor
track: mechanical

## Required Fix

The newest entry is rewritten to cover the `bga doctor --jobserver` row (`UX-1930`) and the `recc_cost.py`
row (`UX-1808`), credited to this row, with the figures re-read.

## Out of Scope

Ordering two lanes' log entries before either lands: the steward's catch-up is where both sides first meet.

## Acceptance Test

`test_the_verification_log_is_true.py` passes on the catch-up branch, and reverting the entry reddens it.

## Outcome (steward catch-up, 2026-12-07) — 🟢 Done

**Premise:** held.

### After

```text
$ python3 -m pytest -q -p no:cacheprovider tests/unit/test_the_verification_log_is_true.py
31 passed
```

The entry credits `UX-1990`, names the doctor row (`UX-1930`) beside the `recc_cost.py` row (`UX-1808`), and
re-reads the figures: `bga analyze --schema` 66 top-level properties, `bga.contracts.ids()` 29.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| M1 | the entry credits `UX-1936` again | 1 of 31 |

### Deviation from the Required Fix

None.

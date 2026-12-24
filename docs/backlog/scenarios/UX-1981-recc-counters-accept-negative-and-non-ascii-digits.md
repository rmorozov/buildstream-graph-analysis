# UX-1981: recc counters accept a negative value and non-ASCII digits

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** brk400 on #400's caught-up head 8766f8d6, 2026-12-07 (/mnt/project-files/steward-breaker-2026-12-04/brk400/REPORT.md) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_recc_line_moves_its_own_counter.py`

**Invariant:** a counter is an ASCII count of 0 or more.

## Motivation

brk400 finding 5 (p7.py): `recc.action_cache_hit:-7|c` gives hits -7, and U+0665 as the value gives hits 5. Each is published as a count. `_METRIC`'s `\d` is Unicode, and its value allows a sign.

## Decision

```text
Route:     `re.ASCII`; a sign on a counted key is one unparsed line. A gauge may still be negative.
```

## Decomposition

Surfaces: `tools/native_trace/recc_cost.py`. Input classes: a negative counter, Arabic-Indic and fullwidth digits, and the UX-1808 fixtures, which must not move.

## Attacks

None.

## Required Fix

Compile `_METRIC` with `re.ASCII`. A negative value on a counted key is one unparsed line.

## Out of Scope

Anything outside the recc fold and its sidecar.

## Acceptance Test

Each of the three hostile values counts 0 and adds 1 unparsed, and a mutation dropping `re.ASCII` reddens it.

## Outcome (session, 2026-12-23)

**Premise:** held.

### After

`-7`, `-0`, U+0665 and U+FF15 count 0 and add one unparsed line each; a negative gauge adds none.

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| M1 | sign accepted | `test_a_signed_or_non_ascii_count_is_unparsed` |
| M2 | not ascii | `test_a_signed_or_non_ascii_count_is_unparsed` |

### Deviation from the Required Fix

None.

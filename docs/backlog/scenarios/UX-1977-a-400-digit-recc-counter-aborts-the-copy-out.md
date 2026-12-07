# UX-1977: a 400-digit recc counter aborts the invocation copy-out

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Codex on #401 (stacked on #400's caught-up head 8766f8d6), 2026-12-07 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_recc_hits_and_misses_are_read_per_element.py::test_a_400_digit_counter_is_one_unparsed_line_and_the_copy_out_completes`

## Motivation

`parse_statsd(['recc.action_cache_hit:' + '9' * 400 + '|c'])` raises `OverflowError: cannot convert float infinity to integer` (`int(float(value))`). `_copy_invocation_log` suppresses only `OSError` around `write_sidecar`, so one hostile statsd file in the bind ends the copy-out of every element after it. That is worse than UX-1972's misattribution: a capture's rows are lost, not moved.

## Decomposition

Surfaces: `tools/native_trace/recc_cost.py` (and its tracer glue). Input classes: a counter past 2**53 alone and
glued to a whole block; the UX-1808 fixtures, which must not move.

## Required Fix

A counter whose value is beyond a double's exact integers (`MAX_VALUE = 2**53`) is one unparsed line. The rest of the file and the other files still parse.

## Out of Scope

UX-1975 (the time a hostile file costs) and UX-1976 (a hostile row in the sidecar itself, read back).

## Acceptance Test

A bind holding a 400-digit hit beside a whole miss, and a second file with a hit: `_copy_invocation_log` copies the invocation log, and the sidecar reads `1-1` as 0 hits, 1 miss and 1 unparsed, and `2-2` as 1 hit. A mutation dropping the bound reddens it.

## Outcome

Restores: the metrics half never costs a copy-out (UX-1808 review 7's invariant, which held for `OSError` only).

| | before | after |
|---|---|---|
| `parse_statsd` on a 400-digit hit | `OverflowError` | hits 0, unparsed_lines 1 |
| `_copy_invocation_log`, hostile file in the bind | raises, the copy-out stops | log copied, two sidecar rows |

| Mutation | Guard |
|---|---|
| `if not abs(value) <= MAX_VALUE:` → `if False:` | red: `OverflowError: cannot convert float infinity to integer` |

`pytest tests/unit/test_recc_hits_and_misses_are_read_per_element.py tests/unit/test_the_recc_fold_conserves_cpu_in_any_shard_split.py`: 647 passed.

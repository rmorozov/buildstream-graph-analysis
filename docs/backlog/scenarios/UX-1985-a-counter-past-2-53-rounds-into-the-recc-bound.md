# UX-1985: a recc counter one past 2**53 rounds back into the bound and is counted

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1977` | **Found by:** brk400b on #400 at 0b57f2dd, 2026-12-07 (finding 5; /mnt/project-files/steward-breaker-2026-12-04/brk400b/REPORT.md) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_recc_hits_and_misses_are_read_per_element.py::test_a_counter_one_past_two_to_the_53_is_unparsed_though_its_float_rounds_back`

## Motivation

`recc.action_cache_hit:9007199254740993|c` read hits 9007199254740992 and 0 unparsed: UX-1977's bound compared `float(value)`, which rounds 2**53 + 1 down to 2**53. UX-1977 says a counter past 2**53 is one unparsed line.

## Decomposition

Surfaces: `tools/native_trace/recc_cost.py` (`_parse_line`). Input classes: 2**53 and 2**53 + 1; the 400-digit case UX-1977 guards.

## Required Fix

Check the value's integer text: more digits than 2**53 has, or an integer above it, is one unparsed line.

## Out of Scope

Negative and non-ASCII digits (UX-1981).

## Acceptance Test

2**53 reads as 2**53 hits, and 2**53 + 1 as 0 hits and 1 unparsed. The float bound reddens it.

## Outcome

Restores: a counter past 2**53 is one unparsed line (UX-1977's Required Fix, now exact at its edge).

| Mutation | Guard |
|---|---|
| the text bound → `not abs(float(value)) <= MAX_VALUE` (UX-1977's) | red: 2**53 + 1 counted |

A value padded with leading zeros past 16 digits is unparsed too; statsd does not pad.

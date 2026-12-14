# UX-1992: a zero-padded recc counter is unparsed

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1985` | **Found by:** brk400c on #400 at 377c0a87, 2026-12-07 (finding 3; /mnt/project-files/steward-breaker-2026-12-04/brk400c/REPORT.md) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_recc_hits_and_misses_are_read_per_element.py::test_a_zero_padded_counter_is_read_by_its_significant_digits`

## Motivation

UX-1985's bound compared the value text's length with 2**53's 16 digits, leading zeros included. So a counter of 1 padded past 16 digits read as one unparsed line, and a file holding only such counters read missing (base: hits 1). Real recc does not pad. The report wrote `0000000000000001` as 17 digits; that string is 16, and it parses on both trees. Past 16 characters it is unparsed.

## Decomposition

Surfaces: `tools/native_trace/recc_cost.py` (`_parse_line`). Input classes: a padded 1 at 21 digits; `000`; 2**53 and 2**53 + 1 (UX-1985's guard).

## Required Fix

Bound the significant digits: strip the sign and the leading zeros before measuring the text.

## Out of Scope

Negative counters (UX-1981).

## Acceptance Test

A hit of 1 padded to 21 digits and a miss of `000` read hits 1, misses 0, unparsed 0. Measuring the unstripped text reddens it.

## Outcome

Restores: a counter is in range by its value, not its spelling (UX-1985's text bound, without the padding edge).

| Mutation | Guard |
|---|---|
| `.lstrip("-").lstrip("0") or "0"` → `.lstrip("-")` | red |

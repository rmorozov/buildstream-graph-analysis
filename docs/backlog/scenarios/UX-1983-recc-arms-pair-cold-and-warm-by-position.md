# UX-1983: the recc arms reader pairs a warm repeat with a cold one by position, not by repeat id

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1812` | **Found by:** Codex on #400 at 0b57f2dd (comment 4822329947), 2026-12-07 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_the_recc_arms_are_one_reading.py::test_a_warm_repeat_is_priced_only_by_the_cold_repeat_with_its_own_id`

## Motivation

`load()` dropped each file's repeat id and `read()` paired a warm repeat with the cold one at the same list position. Given `recc-cold-2.json` alone beside `recc-warm-1.json` and `recc-warm-2.json`, warm 1 was priced from cold 2 and warm 2 went unpriced, and the reader reported no problem and exited 0. That is a wrong `avoid s*` on UX-1812's Run A reading whenever a repeat is missing.

## Decomposition

Surfaces: `tools/recc_arms.py` (`load`, `read`). Input classes: a directory with a missing cold repeat; complete repeats, which must not move; `read()` called with lists (the tests' shape).

## Required Fix

`load` returns `{arm: {repeat: report}}`. `read` prices a warm repeat only from the cold repeat with the same id. A warm repeat with no such cold one is a problem (`<warm>: no <cold> repeat N to price it`), so the reader exits 1. A list is read as repeats 1..n. Problems name the file's own repeat id.

## Out of Scope

The arms' own checks (UX-1812's refusals).

## Acceptance Test

With cold 2, warm 1 and warm 2 on disk, warm 1 reads unpriced with one problem, and warm 2 reads its own cold's 25.7 s. Both mutations redden it.

## Outcome

Restores: a warm arm's avoided CPU is priced from its own cold pass, or the reading is refused.

| Mutation | Guard |
|---|---|
| `load` renumbers repeats 1..n (the id dropped) | red: warm 1 priced 25.7 from cold 2 |
| the missing-cold problem not appended | red: problems empty |

`test_the_directory_reads_repeats_in_numeric_order_and_exit_codes_follow` now reads `(repeat 2)` for `recc-warm-2.json`, where it read `(repeat 1)`. `pytest tests/unit/test_the_recc_arms_are_one_reading.py`: 16 passed.

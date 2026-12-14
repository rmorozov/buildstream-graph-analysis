# UX-1991: two recc arm files that name one repeat id drop one silently

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1983` | **Found by:** brk400c on #400 at 377c0a87, 2026-12-07 (finding 1; /mnt/project-files/steward-breaker-2026-12-04/brk400c/REPORT.md) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_the_recc_arms_are_one_reading.py::test_two_files_naming_one_repeat_id_are_a_problem_never_a_silent_pick`

## Motivation

UX-1983 keyed repeats on `int(id)`. So `recc-cold-1.json` beside `recc-cold-01.json`, or beside a U+0661 id (`\d` is Unicode and `int` reads it as 1), kept whichever path sorted last. In brk400c's a1.py, warm 1 was priced at 90.0 s from the other file against 10.0 s from cold-1, with 0 problems and exit 0. A stale OUT_DIR from a zero-padded run is enough to trigger it.

## Decomposition

Surfaces: `tools/recc_arms.py` (`_FILE`, `load`, `read`). Input classes: `1` with `01`; `1` with a non-ASCII digit; a single file per id, which must not move.

## Required Fix

Repeat ids are ASCII digits (`[0-9]+`). `load` keeps every file that names an id. `read` turns an id held by several files into a problem (`<arm>: N files name repeat R`) and prices no warm repeat from it.

## Out of Scope

A non-numeric id (`recc-cold-x.json`), which is ignored as on base.

## Acceptance Test

cold-1, cold-01 and cold-U+0661 beside warm-1 give the single problem `recc-cold: 2 files name repeat 1`, warm 1 unpriced, and exit 1. Both mutations redden it.

## Outcome

Restores: an arm's repeat is read from exactly one file, or the reading is refused.

| Mutation | Guard |
|---|---|
| `[0-9]+` → `\d+` | red: `3 files name repeat 1` |
| a duplicated id keeps the last file (`reports[-1]`) | red: no problem, warm priced |

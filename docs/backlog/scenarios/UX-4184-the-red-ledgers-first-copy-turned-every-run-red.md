# UX-4184: the red ledger's first copy turned every CI run red

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the merge steward, on main `29992d7d7` after `dev_records.py fetch`, 2026-12-29 | **Serves:** whoever opens a pull request | **Topic:** guards | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_context_map_is_the_tree.py`

## Motivation

`tests/red_ledger.json` has been a declared record since round 151 (`UX-1125`) and was never written, until `UX-4101` repaired its writer and main's run 52348273791 wrote it. Every run that fetches it is red from then on:

```text
AssertionError: entr(y/ies) directly under tests/ the context map does not mention: ['tests/red_ledger.json']
1 failed, 35 passed
```

The map's test reads what is on disk, so for 195 rounds it could not say that the line was missing. `make push-check` was green for the same reason.

## Decomposition

surfaces: `docs/contributing/fixing-guide.md` §6; `test_the_context_map_is_the_tree.py`
inputs: each declared record, there and not there
gap: the map's other half refuses a path that is not on disk, so a line written before the first copy would be red too
track: mechanical

## Required Fix

The map names the ledger. Both halves of the test take a declared record (`dev_records.RECORD_PATHS`) as there, on disk or not.

## Out of Scope

The records that are not under `tests/`: the map has no line per file there.

## Acceptance Test

With no record on disk, the test is red where the map lacks a record's line and green where it has every one. Mutation: each half reads the disk again.

## Outcome

`python3 -m pytest -n0 tests/unit/test_the_context_map_is_the_tree.py`, on main `29992d7d7` and on this tree:

```text
                                       before               after
the ledger on disk, no line for it     1 failed, 35 passed  1 failed, 36 passed
no record on disk, no line for it      the ledger unsaid    1 failed, 36 passed: the ledger named
no record on disk, every line there    1 failed, 35 passed  37 passed
every record on disk, every line there 36 passed            37 passed
```

| mutation | reddened |
|---|---|
| the ledger's line out of the map, no record on disk | `test_every_test_entry_is_on_the_map` |
| the entries are read from the disk alone | `test_a_record_is_on_the_map_before_its_first_copy` |
| the existence check reads the disk alone | that test and `test_the_map_names_nothing_that_does_not_exist` |
| the existence check finds nothing absent | `test_a_record_is_on_the_map_before_its_first_copy` |

**Deviation:** the two lines of the map are those of pull request 588, byte for byte, so that the two merge cleanly.

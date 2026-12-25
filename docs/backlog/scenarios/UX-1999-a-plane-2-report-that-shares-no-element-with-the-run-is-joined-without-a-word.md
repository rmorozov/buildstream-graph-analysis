# UX-1999: a Plane 2 report that shares no element with the run is joined without a word

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** walk seed 8 (2026-12-07) | **Serves:** R3, R6 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_report_of_another_build_is_not_joined.py`

## Decomposition

Input classes: Plane 2 report of this run, of another run (no shared element), partly shared. Journey: extends walk seed 7's Plane 2 class.

## Motivation

With `tests/fixtures/same_build_twice_incremental/run` (4 elements) and `tests/fixtures/macro_micro/plane2.json` (9 elements, none of them the run's):

- `bga correlate inc/run macro_micro/plane2.json --format json` exits 0, stderr empty, `coverage` reads
  `joined_elements: 9, plane1_elements: 4, plane2_elements: 9` and lists all 9 as `undeclared_plane2_elements`.
  A join of 0 elements reports 9.
- `bga analyze inc/run --plane2 macro_micro/plane2.json --format text` says "Plane 2 was not captured for this run" (line 98)
  and then "Plane 2 measured this run, so the join can say whether lib3.bst is compute-bound" (line 106).

## Required Fix

`joined_elements` counts the elements on both sides; a pair that shares none is refused or warned on stderr as belonging to
different runs; `analyze`'s Plane 2 sentence and its Next line agree.

## Out of Scope

Matching renamed elements across runs.

## Acceptance Test

The pair above: correlate's coverage reads 0 joined and stderr names the mismatch; analyze prints one Plane 2 state. A
mutation that counts the union reddens it.

## Decision

- **Warned and not used, not refused.** `bga correlate` still prints Plane 1's half, so a non-zero exit would lose an answer; `analyze` and `compare` read the sibling unasked.
- `plane2.other_build` decides: the report traced `.bst` names and none of them, on its last `:` component, is in the run. A report that shares one name is this run's, and its strangers are listed as undeclared, as before.
- A report whose names are not elements (`element_attribution.reliable` false) keeps its own older sentence.

## Outcome

Round 312, 2026-12-25. The pair of the Motivation, `main` at `698d477bb` and here:

```text
correlate --format json   main  joined_elements 9, plane1 4, plane2 9   exit 0, stderr empty
                          here  joined_elements 0, plane1 4, plane2 9   exit 0
  stderr  Warning: macro_micro/plane2.json joins nothing. The Plane 2 report shares no element with this run: it traced
          app.bst, codegen.bst, core.bst and 6 more. It is from a different build, or its names are not elements.
analyze --plane2          main  "Plane 2 measured this run, so the join can say whether lib3.bst is compute-bound"
                          here  Plane 2: The Plane 2 report shares no element with this run ... It is not used here.
```

`analyze`'s second, contradicting line of the Motivation was already gone on `main` (`UX-2855`). The memory envelope, the capacity block and
the page's status line no longer read such a report either.

| mutation | reddened |
|---|---|
| the union is counted as joined | `test_correlate_joins_none_and_says_so`, `test_a_report_that_shares_some_joins_those` |
| the other build's rows are kept | `test_its_memory_is_not_this_builds` |
| the reason is dropped from the document | `test_correlate_joins_none_and_says_so` |
| `correlate` warns nothing | `test_correlate_joins_none_and_says_so` |
| `analyze` attaches it | `test_analyze_uses_none_of_it_and_prints_one_plane_2_state` |
| `compare` uses it | `test_compares_memory_note_is_not_taken_from_it` |
| names meet in full only; unreliable names count as another build | `test_what_does_not_show_another_build_is_not_called_one` |

The second one passed at first: the pair of the Motivation has no host memory, so no envelope either way. The guard now renames the macro report's elements instead.

The verifier held this row twice. `whatif --split` and `--drop-edge`, on the page too, still priced with the other build's report; they now refuse it as
they refuse a missing one (`test_a_whatif_does_not_price_with_it`). A report naming junctioned elements without their junction joined 0 and gave no reason; it
does now (`test_short_names_of_junctioned_elements_join_none_and_say_why`). Undoing either reddens its test.

**Deviation from the Required Fix:** none.

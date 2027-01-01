# UX-4659: how many builders to set is asked of five blocks

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-4658 | **Found by:** the plan of the new report page, 2026-12-31, chosen by the owner | **Serves:** R4, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_builders_are_read_off_the_sweep.py`

## Motivation

The recommendation, the sizing card, the occupancy, the ready queue and the capacity verdict each answer a part of "how many builders". The sweep behind the recommendation is a table of numbers with no mark on the run's own. Its replay can say that 2 builders are faster than 3, and no line on the page says why. A run whose job pool has no ceiling drew an error in the place of its row.

## Decomposition

surfaces: `part_machine.js`; the machine's rules in `style.css`; the blocks it replaces in `sections.js` and `chapters.js`
inputs: no sweep, a sweep that rises, one that falls, one that is flat past the knee; no host CPU series; no memory reading; a job pool with no ceiling; elements that waited for a core and none
track: judgement

## Required Fix

One row a question: how many builders, did elements get the cores they asked for, when did a core stand idle, is there enough memory, would remote execution help, did the shared job slots help. The builders are bars of the published sweep, the run's own marked. Where a length grows with builders the row says that this is the model, not the machine.

## Out of Scope

The replay itself. `capacity_sweep` takes the time elements waited for a core off every count under the run's own, read from this one run, so a lower count can replay shorter: 107.8 min with 2 builders against 112.4 with 3 on one field build. The row says so; whether the replay should is a question for the analysis.

## Acceptance Test

`tests/unit/test_the_builders_are_read_off_the_sweep.py`. Mutations: the mark stands on the recommended count; the sentence on the model is always said; the shortest waits are drawn and not the longest.

## Outcome (round 379, 2026-12-31) — 🟢 Done

**Premise:** held — with one correction: the replay that favours 2 builders over 3 is the analysis's own arithmetic, so the page can only say so.

### The gap and the close, measured

Words of the chapter opened with its rows shut: golden 187, now 73; `macro_micro` 139, now 113; a field build 150 and 150. Bytes and nodes are in `UX-4658`, measured for the three tasks together.

The rows of `macro_micro`: "2, not 4: the dependencies are the limit"; "Yes: 4 builders peak near 613.7 MiB of 15.7 GiB"; "At most: 43.2 s with whole elements sent away, 5.2 s with compiles sent away". A job pool with no ceiling is a row, not an error.

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| A1 | the mark stands on the knee and not on the run's own count | `test_a_bar_is_as_long_as_its_replay_and_the_run_s_own_is_marked` |
| A2 | the sentence on the model is always said | `test_a_length_that_grows_is_called_the_model` |
| A3 | the shortest waits are drawn and not the longest | `test_a_wait_for_a_core_is_the_wait_that_was_measured` |

### Deviation from the Required Fix

None. A sweep that is flat past the knee is one line, "5 to 8", and not a line a count.

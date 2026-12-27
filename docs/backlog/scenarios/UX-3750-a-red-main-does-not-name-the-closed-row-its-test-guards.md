# UX-3750: a red main does not name the closed row whose guard failed

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the retros of 2026-12-14 and 2026-12-21, carried twice; the triage of proposals never filed, 2026-12-26 (Ruslan's choice; round 324) | **Serves:** the merge steward | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `process` · ours

**Guard:** `tests/unit/test_a_failed_suite_names_what_failed.py`

## Motivation

A closed row names its guard. When that test fails on main later, nothing connects the two, so the sighting is written down by hand or not at all. The retro of 2026-12-21 found
a test that guards four closed rows red on main with no row naming it; on 2026-12-25 two more sightings, of `UX-3667` and `UX-3295`, stayed owed in a hand-over note.

## Decomposition

surfaces: `tools/dev_red_ledger.py`, the rows' `Guard:` and `Flake:` fields
inputs: a test named by no row, by one, by several; an open and a closed row; a cancelled run
track: judgement: where it is said, in the run's summary or the ledger

## Required Fix

A red test on main is reported with each row that names its file, and says when the row is closed.

## Out of Scope

Reopening a row by itself: a person judges that. Retrying the test, which hides the sighting.

## Acceptance Test

Given a junit with one failing file that guards a closed row, the report names that row; a file no row names is reported as unnamed.

## Outcome (round 342, 2026-12-27) — 🟢 Done

**Premise:** held.

It is said in the run and not in the ledger: `tools/dev_junit_tail.py`, the last step of each suite job, runs on every red run of main and of a pull request, and its
output is what the steward opens first.

### After

`python3 tools/dev_junit_tail.py` on a junit with three red files; two of the names are real:

```text
the rows that name each red file as their guard or their flake (UX-3750):
  test_a_minted_pools_books_hold_under_every_fault.py - closed: UX-3295, UX-3068, UX-3065, UX-2697, ... (21 ids, the newest first)
  test_a_round_nobody_named.py - no row names it
  test_the_report_fits_a_budget_per_process.py - open: UX-3980; closed: UX-3782
```

The same lines go to the job's summary page. Only `**Guard:**` and `**Flake:**` of a task's header are read, since a file named in its text is not one it guards; all
2,300 files take 0.1 s. The `bst-tests` job wrote no junit, so its reds named neither tests nor rows: it writes one now and has the same last step.

### Mutations verified red and reverted (7)

| # | mutation | reddened |
|---|---|---|
| T1 | `Flake:` is not read | 1 failed, 12 passed |
| T2 | the whole task file is read, not its header | 1 failed, 12 passed |
| T3 | an open row is said to be closed | 1 failed, 12 passed |
| T4 | the job's summary page is not written | 1 failed, 12 passed |
| T5 | the bst job keeps no junit | 1 failed, 12 passed |
| T6 | its first run, the bst tier alone, keeps none | 1 failed, 12 passed |
| T7 | the junit of the root-only cells is not read | 1 failed, 12 passed |

### Deviation from the Required Fix

`tools/dev_red_ledger.py` is untouched. It was read for this row and has recorded nothing since it was written: `UX-4101`.

Codex on PR 580 found that the bst tier, which runs before the suite in that job, wrote no junit. The guard now reads each run of a job that runs the suite, and found the root-only cells of the
`test` job as well.

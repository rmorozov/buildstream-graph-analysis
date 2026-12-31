# UX-4653: a trial answers for another build than the one on screen

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-4652 | **Found by:** the plan of the new report page, 2026-12-31, read in code | **Serves:** R1, R3 | **Topic:** viewer | **Area:** tools/bga_view.py | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_trial_asks_the_build_on_screen.py`

**Raises:** `tools/bga_view.py` - `_root_for` finds the build a trial names, for both trials.

## Motivation

`bga view` shows an earlier build with `?run=`. The box "what if I fix these" and the box "what rebuilds if I change this" then ask the server without naming the build, and the server answers for the newest one. The answer is right for a build the reader is not looking at, and nothing says so.

## Decomposition

surfaces: `_blast`, `_whatif` and `_root_for` in `tools/bga_view.py`, the two requests in `bga/viewer/app.js`, `drawParts` in `bga/viewer/chapters.js`
inputs: no `?run=`, the newest build, an earlier one, an unknown one
track: judgement

## Required Fix

The page sends the build on screen with each trial and the server answers for it; a build the store does not hold falls back to the one the server was started on, as every other document does. The seam a part draws through (`drawParts`) comes here too, so that the parts can be replaced one at a time.

## Out of Scope

New trials.

## Acceptance Test

`tests/unit/test_a_trial_asks_the_build_on_screen.py`. Mutation: the page leaves `?run=` out.

## Outcome (round 379, 2026-12-31) — 🟢 Done

**Premise:** held — `_blast` and `_whatif` read `self.run_root`, and neither request carried `?run=`.

### The gap, measured

```text
$ pytest tests/unit/test_a_trial_asks_the_build_on_screen.py, each half undone (A1, A2 below)
the page: no blast.json request names the run · the server: 20260102 answers for 20260101
```

### After

```text
3 passed: no run named, an earlier one, an unknown one, on both endpoints; and the page's own request
```

`_root_for` reads the run a request names, as `_for_run` does for documents. `drawParts` lets one part replace the blocks it names while the others stay.

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| A1 | the page leaves `?run=` out | `test_the_page_names_the_run_it_shows` |
| A2 | the server reads `run_root` for `whatif.json` | `test_the_server_answers_for_the_run_that_was_named[whatif.json...]` |
| A3 | a part's rows lose their place | `test_a_part_that_draws_replaces_the_blocks_it_names` |

### Deviation from the Required Fix

None.

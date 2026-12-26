# UX-3735: `BGA_RATE` prices the terminal alone and `builds_per_day` the page alone

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the role audit of 2026-12-26, chosen by the owner | **Serves:** R8, who funds a fix | **Topic:** cli | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_build_time_in_the_teams_units.py, tests/unit/test_a_saving_is_priced_per_day.py

## Motivation

`UX-596` converts in `analyze` and `whatif`, `UX-1276` on the page. A lead who sets both reads money in one place and hours in the other, and what a
fix is worth in money a day in neither.

## Decomposition

surfaces: `bga/report/rate.py`, `bga/build_rate.py`, `bga/report/text.py`, `bga/whatif.py`, `tools/bga_view.py`, `bga/viewer/decision.js`, `app.js`; `cli.md`
gap: two rates, two surfaces, one each
track: bounded

## Required Fix

Both surfaces price a saving in the compute it frees: core-hours, the time x the CPUs declared for the build, else those its host showed. No setting is
needed. With `builds_per_day` declared both say a day too. The owner asked for this in review: a price tied to a currency is not one that `bga` can measure.
`BGA_RATE` stays in the terminal as released, off the page and out of the help. Neither setting enters a published document.

## Out of Scope

A default rate; a sum over projects; `whatif --drop-edge` and `--split`, which price no element; the core-hours that processes used, where Plane 2 saw them.

## Acceptance Test

Terminal and page on one run, with and without `builds_per_day`, and on a capture that names no cores. Dropping the cores or the day on either surface, or a
day priced as one build, reddens it.

## Outcome (round 322, 2026-12-26)

**Premise:** held. First built as money on both surfaces, then changed to core-hours before the merge.

`bga analyze` on `macro_micro`, 4 cores: `the whole build 46.13s = 0.0513 core-hours`, `core.bst 12.05s = 0.0134 core-hours`. This is what a build
reserves and not what it used, and with no declared budget it assumes a host to itself; both surfaces say so. `run_instance.priced_cpus` is the one count both
read, checked once: a quota is in no count a host shows, so a declared `cpu_budget` wins.

The verifier found that the report which ends `bga snapshot` had no day price, and that no line answered "what does build time cost". The first row of
*Compute Cost* is the whole build, unless the build failed. The page prices each fix, not the build and not the fixes together, and says
in the first *Why* where the core-hours come from. CI found the first wording too long for a phone and the figure too long for one: four decimals at most.
On a phone the figure is in each *Why*: a line of its own cost 72 px of the way to the next step, whose budget allows 46.

| # | mutation | reddened |
|---|---|---|
| M1 | the cores left out of the figure, or a count of 0 accepted | `test_build_time_in_the_teams_units.py` |
| M2 | a day priced as one build, terminal and page | `test_build_time_in_the_teams_units.py`, `test_a_saving_is_priced_per_day.py` |
| M3 | the block absent without a rate | `test_build_time_in_the_teams_units.py` |
| M4 | `whatif` not told the cores, 2 | `test_whatifs_saving_is_in_the_teams_units.py` |
| M5 | the page not told the cores | `test_a_saving_is_priced_per_day.py` |
| M6 | the exported or the served manifest without the build rate, 2 | `test_a_saving_is_priced_per_day.py` |
| M7 | the whole of a failed build priced; a builders step not priced | `test_build_time_in_the_teams_units.py` |
| M8 | a rate past 1e12, or past a billion builds a day, accepted, 2 | `test_build_time_in_the_teams_units.py` |
| M9 | the budget ignored; the host manifest not read; a count that is no count accepted, 3 | `test_build_time_in_the_teams_units.py` |
| M10 | a tail's time not bounded, 2 | `test_the_queue_wait_reaches_the_terminal.py` |
| M11 | the figure left on the row on a phone | `test_a_saving_is_priced_per_day.py` |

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

Both surfaces price at whichever rate is set, and with both say a day in money. Each figure carries its rate. With neither set nothing changes. A
malformed `BGA_RATE` is said by `bga view` too. Neither rate enters a published document.

## Out of Scope

A default rate; a sum over projects; `whatif --drop-edge` and `--split`, which price no element.

## Acceptance Test

Terminal and page on one run at each rate, both and neither. Dropping either rate on either surface, or a day priced as one build, reddens it.

## Outcome (round 322, 2026-12-26)

**Premise:** held. The page prints what it priced before when `BGA_RATE` is not set.

The verifier found that the report which ends `bga snapshot` had no day price, and that no line answered "what does build time cost". Both read the rate from
`analyzed` now, and the first row of *In Your Units* is the whole build. The page prices each fix, not the build and not the fixes together.

| # | mutation | reddened |
|---|---|---|
| M1 | the money rate not read by `analyze` or `whatif`, 2 | `test_build_time_in_the_teams_units.py`, `test_a_saving_is_priced_per_day.py` |
| M2 | a day priced as one build, terminal and page | `test_build_time_in_the_teams_units.py`, `test_a_saving_is_priced_per_day.py` |
| M3 | the page given no money rate, 2 | `test_build_time_in_the_teams_units.py`, `test_a_saving_is_priced_per_day.py` |
| M4 | a malformed rate not said by `view` | `test_build_time_in_the_teams_units.py`, `test_a_saving_is_priced_per_day.py` |
| M5 | the served manifest without the rates | `test_build_time_in_the_teams_units.py`, `test_a_saving_is_priced_per_day.py` |
| M6 | the whole build left out | `test_build_time_in_the_teams_units.py`, `test_a_saving_is_priced_per_day.py` |
| M7 | an infinite rate accepted | `test_build_time_in_the_teams_units.py`, `test_a_saving_is_priced_per_day.py` |

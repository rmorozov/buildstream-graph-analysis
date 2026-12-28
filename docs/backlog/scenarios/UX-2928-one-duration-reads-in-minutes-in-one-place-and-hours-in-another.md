# UX-2928: one duration reads in minutes in one place and hours in another

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the `bga view` design review, round 266, 2026-12-23 (`/mnt/project-files/view-ui-review/round-266/`) | **Serves:** R1, R4 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_size_decides_what_is_shown_first.py`

## Motivation

On L the first action reads "saves 136.5 min" and the step under it "worth 2.3 h". "Where the time went" says 139.5 min
and the findings 2.3 h. On D it is 215.2 min, 3.5 h and "T∞=3.4 h, LB=3.4 h" beside 8.2 min of headroom, which those
two rounded figures cannot show. `primitives.js`'s `seconds()` never leaves minutes; `format.js`'s `duration()` turns to
hours at 90 minutes. The comment between them calls the split deliberate and waits for `UX-201`, now closed.

F, L, D: freedesktop-sdk captures 50603910266, 47211049173, 46757126385; S: `bga gen-synthetic --store --seed 1 --layers 40
--width 60 --workload binaries`; N: the 300-element project, 4 builders x 4 jobs on 4 cores. Page code: PR 470 at `8eaa1ca87`.

## Decomposition

surfaces: `seconds()` in `bga/viewer/primitives.js`, `duration()` in `format.js`, the Python `qty.duration`
inputs: durations under 90 s, under 90 min, over 90 min
journey: reading one saving in three places
gap: two formatters for one quantity on one screen

## Required Fix

One rule for a duration on the page and in the text it carries. Above 90 minutes it keeps the minutes, as "2 h 17 min".

## Out of Scope

Axis ticks, where a shorter form may stay.

## Acceptance Test

On a planted run over 90 minutes the hero, the bars and the findings print one string for the build's length;
restoring `seconds()` in the hero reddens it.

## Outcome (round 268, 2026-12-23)

Before is `8eaa1ca87`, after is this commit; read in the browser and in `bga analyze`.

```text
L, first action   before  "saves 136.5 min" and "worth 2.3 h"   after  "2 h 17 min" in both
D, the wall       before  "215.2 min" and "3.5 h"              after  "3 h 35 min" in both
```

`primitives.js` holds the page's one `duration`; `bga/shown.py` states the same rule, and the guard compares the two.

`python -m pytest -q tests/unit/test_size_decides_what_is_shown_first.py` prints `14 passed`; under each mutation:

| mutation | first red |
|---|---|
| decimal hours on the page | `test_a_duration_prints_one_way_in_the_text_and_on_the_page` |
| decimal hours in the text | the same |

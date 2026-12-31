# UX-4652: the page has the look of a tool for its authors

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4651 | **Found by:** the plan of the new report page, 2026-12-31, chosen by the owner | **Serves:** R1, R3 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_every_control_has_a_resting_appearance.py`

## Motivation

Blue is used for links, for bars and for marks at once, controls have four kinds of edge, and the styles are a quarter of the page's bytes because they alone travel unpacked.

## Decomposition

surfaces: `bga/viewer/style.css`, the page's own half in `tools/bga_view.py`, §4.2 and §6d of `docs/design/styleguide.md`
inputs: dark, light, print; 1,440 and 390 px; the served page and the saved one; a browser without scripts
track: judgement

## Required Fix

Cards on a ground, wells in a card; blue only for what can be pressed, teal for measured time; one look for every field and five grades of button, one of them blue words with no ground. The styles travel packed with the modules, and what shows before they are read is not a bare page.

## Out of Scope

Which parts the page has.

## Acceptance Test

`tests/unit/test_every_control_has_a_resting_appearance.py`. Mutation: a field drawn on the card's own colour.

## Outcome (round 379, 2026-12-31) — 🟢 Done

**Premise:** held — the styles were 56,062 of the page's own 221,449 bytes, unpacked beside packed modules.

### The gap, measured

```text
$ python3 -m tools.bga_view 798668ba/capture/run --export page.html     (c89d37e9d)
the page's own half 221,449 B, limit 223,000
```

### After

```text
the page's own half 180,801 B; no error, no sideways scroll at 1,440 and 390, dark and light
```

One gzip holds the styles and the modules; the ground and the ink are inline, so the page does not flash. Every field rests in one look, and the dashed button is blue words with no ground (§6d). Paper has no ground.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | the jump box is drawn on the card's own colour | `test_every_control_is_one_of_the_declared_looks` |

### Deviation from the Required Fix

None.
